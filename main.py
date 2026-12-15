"""Voice butler: the window runs on the main thread, the agent loop on a worker thread."""
# ---- keep the terminal clean. This block must run BEFORE torch / transformers / kokoro are imported.
import logging
import os
import warnings

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
warnings.filterwarnings("ignore")
for _name in ("transformers", "huggingface_hub", "kokoro", "phonemizer", "httpx"):
    logging.getLogger(_name).setLevel(logging.ERROR)
try:
    from loguru import logger as _loguru   # kokoro logs through loguru
    _loguru.remove()
except ImportError:
    pass

import threading
import time
import traceback

import config
from ui import window
from ui.state import state


def trim(messages: list) -> None:
    """Keep the system prompt + the last few exchanges. Raw tool output (search results, paper lists,
    tool calls) is dropped after the turn: what the butler said is his memory. This keeps every
    later prompt short, which is what keeps the model fast late in a conversation."""
    keep = [m for m in messages[1:]
            if m["role"] in ("user", "assistant") and m.get("content") and not m.get("tool_calls")]
    tail = keep[-config.HISTORY_MESSAGES:]
    while tail and tail[0]["role"] != "user":
        tail.pop(0)
    messages[:] = messages[:1] + tail


def agent_loop():
    try:
        state.set_status("loading", "Loading speech recognition, voice and language model "
                                    "(the first run also downloads the model)...")
        from agent import cache, hardware      # heavy imports happen here so the window opens instantly
        from agent.llm import fast_path, respond
        from audio.stt import listen
        from audio.tts import Speaker

        cache.init()
        speaker = Speaker()
        messages = [{"role": "system", "content": config.SYSTEM}]
        hardware.report()
        speaker.new_turn()
        speaker.say("Good day. How may I be of service?")
        while not state.should_quit:
            speaker.wait()                       # don't listen to ourselves
            time.sleep(config.POST_SPEECH_GAP_S)  # let the room go quiet
            user = listen()
            if len(user) < 2:
                continue
            print("[you]", user)
            state.set_status("thinking", "")
            speaker.new_turn()
            if user.lower().strip(" .!") in {"goodbye", "exit", "quit"}:
                speaker.say("Very good. Do call if you need me.")
                speaker.wait()
                state.should_quit = True
                break
            messages.append({"role": "user", "content": user})
            if not fast_path(user, messages, speaker):   # weather / time / date skip the model
                respond(messages, speaker)
            cache.finish_turn()                  # tmp copies -> cache (or delete)
            trim(messages)
    except Exception as e:
        traceback.print_exc()
        state.set_status("error", str(e))


def main():
    window.run(lambda: threading.Thread(target=agent_loop, daemon=True).start())
    os._exit(0)  # make sure audio threads don't keep the process alive


if __name__ == "__main__":
    main()