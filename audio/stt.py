"""Speech-to-text: patient turn-taking (waits longer if you sound unfinished) + faster-whisper.
Also returns lines typed into the window, so voice and typing share one pipeline."""
import re
import time
from collections import deque

import numpy as np
import sounddevice as sd
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

import config
from agent import hardware
from ui.state import state

_dev = hardware.device()
_dtype = torch.float16 if _dev == "cuda" else torch.float32
_proc = WhisperProcessor.from_pretrained(config.STT_MODEL)
_model = WhisperForConditionalGeneration.from_pretrained(config.STT_MODEL, torch_dtype=_dtype).to(_dev).eval()
print(f"[stt] {config.STT_MODEL} on {_dev.upper()}")


def _decode(audio: np.ndarray) -> str:
    """Transcribe up to 30 s of 16 kHz mono float32 audio."""
    feats = _proc(audio, sampling_rate=16000, return_tensors="pt").input_features.to(_dev, _dtype)
    with torch.inference_mode():
        ids = _model.generate(feats, max_new_tokens=160)
    return _proc.batch_decode(ids, skip_special_tokens=True)[0].strip()


_decode(np.zeros(16000, dtype=np.float32))  # warm-up so the first real turn is not slow

_OPEN_ENDERS = {"and", "but", "so", "or", "because", "the", "a", "an", "to", "of", "with", "for", "in",
                "on", "about", "like", "um", "uh", "umm", "uhh", "hmm", "then", "if", "that", "my", "your",
                "at", "from", "also", "is", "are", "was", "i", "it", "we", "you", "as", "than", "when"}


def _transcribe(frames) -> str:
    audio = np.concatenate(frames)[:, 0].astype(np.float32)
    step = 30 * 16000                       # Whisper handles 30 s at a time
    parts = [_decode(audio[i:i + step]) for i in range(0, len(audio), step) if i == 0 or len(audio) - i > 4800]
    return " ".join(p for p in parts if p).strip()


def _unfinished(text: str) -> bool:
    """Does this sound like the speaker was about to continue?"""
    t = text.strip()
    if not t:
        return False
    if t.endswith((",", "-", "…", "...")):
        return True
    last = re.sub(r"[^\w']", "", t.split()[-1]).lower()
    return last in _OPEN_ENDERS and not t.endswith(("?", "!"))


def listen() -> str:
    """Block until the user finishes a turn (by voice) or types something; return the text."""
    if not state.typed.empty():
        return state.typed.get()
    state.set_status("listening", "Speak when ready, or type below")

    sr, block = 16000, 480  # 30 ms blocks
    end_blocks = int(config.END_SILENCE_S / 0.03)
    extra_blocks = int(config.CONTINUE_WAIT_S / 0.03)
    pre = deque(maxlen=10)  # ~300 ms of audio kept from before speech starts
    frames, started, silence, limit, awaiting, text = [], False, 0, end_blocks, False, ""

    with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block,
                        device=config.MIC_DEVICE) as mic:
        while not state.should_quit:
            if not state.typed.empty():
                state.mic_level = 0.0
                return state.typed.get()
            data, _ = mic.read(block)
            rms = float(np.sqrt(np.mean(data ** 2)))
            state.mic_level = rms
            loud = rms > config.MIC_THRESHOLD

            if not started:
                pre.append(data)
                if loud:
                    started = True
                    frames.extend(pre)
                    state.set_status("listening", "Hearing you...")
                continue

            frames.append(data)
            if loud:
                silence, limit = 0, end_blocks
                if awaiting:
                    awaiting = False
                    state.set_status("listening", "Hearing you...")
                continue

            silence += 1
            if silence <= limit:
                continue
            if awaiting:          # we waited for a continuation and nothing came: you're done
                break
            state.set_status("transcribing", "")
            t0 = time.time()
            text = _transcribe(frames)
            print(f"[time] transcribed {len(frames) * 0.03:.1f}s of audio in {time.time() - t0:.1f}s")
            if _unfinished(text):  # sounds like you're mid-sentence: be patient a bit longer
                awaiting, limit = True, silence + extra_blocks
                state.set_status("listening", "Take your time...")
                continue
            break

    state.mic_level = 0.0
    if not frames or state.should_quit:
        return ""
    print("[heard]", text)
    return text
