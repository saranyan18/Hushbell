"""Text-to-speech: text queue -> Kokoro synth thread -> audio queue -> playback thread.
The first thing said each turn is held back by a short 'breath' (synthesis runs during it)."""
import queue
import re
import threading
import time

import numpy as np
import sounddevice as sd
from kokoro import KPipeline

import config
from agent import hardware
from ui.state import state

_SUBS = [(r"°\s*C", " degrees Celsius"), (r"°\s*F", " degrees Fahrenheit"), (r"°", " degrees"),
         (r"(\d)\s*%", r"\1 percent"), (r"km/h", " kilometres per hour"), (r"\bmph\b", " miles per hour"),
         (r"&", " and ")]


def normalize_for_speech(text: str) -> str:
    for pat, rep in _SUBS:
        text = re.sub(pat, rep, text)
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    def __init__(self):
        dev = hardware.device()
        for extra in ({"device": dev, "repo_id": "hexgrad/Kokoro-82M"}, {"repo_id": "hexgrad/Kokoro-82M"}, {}):
            try:                                   # older kokoro versions lack some of these arguments
                self._tts = KPipeline(lang_code=config.TTS_LANG, **extra)
                break
            except TypeError:
                continue
        print(f"[tts] kokoro voice {config.VOICE} on {dev.upper()}")
        try:                                   # warm-up so the first sentence is not slow
            for _ in self._tts("Ready.", voice=config.VOICE, speed=config.VOICE_SPEED):
                pass
        except Exception as e:
            print("[tts] warm-up skipped:", e)
        self._text_q: queue.Queue = queue.Queue()
        self._audio_q: queue.Queue = queue.Queue()
        self._not_before = 0.0
        self._turn_started = False
        self._turn_t0 = time.time()
        self._logged = True
        threading.Thread(target=self._synth, daemon=True).start()
        threading.Thread(target=self._play, daemon=True).start()

    def new_turn(self) -> None:
        """Call at the start of every turn so the next first utterance gets its breather."""
        self._turn_started = False
        self._turn_t0 = time.time()
        self._logged = False

    def say(self, text: str) -> None:
        """Queue text to be spoken. Returns immediately."""
        text = normalize_for_speech(text)
        if not text:
            return
        if not self._turn_started:
            self._turn_started = True
            self._not_before = time.time() + config.REPLY_BREATH_S
        print("[butler]", text)
        self._text_q.put(text)

    def wait(self) -> None:
        """Block until everything queued has been fully played."""
        self._text_q.join()
        self._audio_q.join()

    def _synth(self):
        gap = np.zeros(int(24000 * config.SENTENCE_PAUSE_S), dtype=np.float32)
        while True:
            text = self._text_q.get()
            try:
                for _, _, audio in self._tts(text, voice=config.VOICE, speed=config.VOICE_SPEED):
                    self._audio_q.put(np.asarray(audio, dtype=np.float32))
                self._audio_q.put(gap)
            finally:
                self._text_q.task_done()

    def _play(self):
        with sd.OutputStream(samplerate=24000, channels=1, dtype="float32") as out:
            while True:
                chunk = self._audio_q.get()
                delay = self._not_before - time.time()
                if delay > 0:
                    time.sleep(delay)
                if not self._logged and float(np.abs(chunk).max()) > 0.01:
                    self._logged = True
                    print(f"[time] butler started speaking {time.time() - self._turn_t0:.1f}s after you finished")
                for i in range(0, len(chunk), 1200):  # 50 ms slices so the orb follows the voice
                    piece = chunk[i:i + 1200]
                    state.out_level = float(np.sqrt(np.mean(piece ** 2)))
                    out.write(piece.reshape(-1, 1))
                if self._audio_q.qsize() == 0:
                    state.out_level = 0.0
                self._audio_q.task_done()