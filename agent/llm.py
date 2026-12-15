"""Agent loop: fast path for obvious requests, otherwise generate -> breathe -> speak, with tools."""
import json
import random
import re
import threading
import time
from datetime import datetime

import config
from agent import model
from agent.tools import TOOLS, run_tool, wants_ack
from ui.state import state

TAG = "<tool_call>"
_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_FIRST = re.compile(r"(?<=[.!?,;:])\s+|\n")  # comma-level streaming: first chunk may break at a comma
_REST = re.compile(r"(?<=[.!?])\s+|\n")


def sentences(chunks, split_first_on_comma=False):
    """Turn a token stream into sentence-sized pieces as soon as they complete."""
    buf, first = "", True
    for c in chunks:
        buf += c
        while (m := (_FIRST if (first and split_first_on_comma) else _REST).search(buf)):
            piece, buf = buf[:m.start()].strip(), buf[m.end():]
            if piece:
                yield piece
                first = False
    if buf.strip():
        yield buf.strip()


def clean_for_speech(s: str) -> str:
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    s = re.sub(r"[*_`#>]+", "", s)
    s = re.sub(r"https?://\S+", "", s)
    return s.strip()


def parse_calls(text: str) -> list[tuple[str, dict]]:
    calls = []
    for m in _CALL_RE.finditer(text):
        try:
            d = json.loads(m.group(1))
            calls.append((d["name"], d.get("arguments") or {}))
        except (json.JSONDecodeError, KeyError):
            pass
    return calls


# ---------------------------------------------------------------- fast path (no language model)
_WEATHER = re.compile(r"\b(weather|forecast)\b", re.I)
_PLACE = re.compile(r"\b(?:in|for|at)\s+([A-Za-z][A-Za-z .'\-]{1,40}?)\s*"
                    r"(?=$|[?.!,]|\b(?:today|tomorrow|tonight|now|please|right now|this)\b)", re.I)
_NOT_PLACES = {"my area", "my location", "my city", "my place", "my town", "here", "this area", "the area",
               "today", "tomorrow", "tonight", "now", "the week", "the weekend", "the morning", "the evening"}
_TIME = re.compile(r"\b(what(?:'s| is) the time|what time is it|tell me the time|current time|time is it)\b", re.I)
_DATE = re.compile(r"\b(what(?:'s| is)(?: the)? (?:date|day)(?: today)?|what day is it|today's date|"
                   r"tell me the date)\b", re.I)


def _ordinal(n: int) -> str:
    return f"{n}th" if 10 <= n % 100 <= 20 else f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def _place_from(text: str) -> str:
    m = _PLACE.search(text)
    if not m:
        return ""
    place = m.group(1).strip(" .'-")
    low = place.lower()
    if low in _NOT_PLACES or re.search(r"\b(weather|forecast|the|my|today|me)\b", low):
        return ""
    return place


def fast_path(text: str, messages: list, speaker) -> bool:
    """Obvious requests (weather, time, date) are answered directly, skipping the language model
    (saves 3+ seconds). Returns True if it handled the request. Switch off with FAST_PATH = False."""
    if not getattr(config, "FAST_PATH", True) or len(text.split()) > 14:
        return False
    now = datetime.now()
    if _WEATHER.search(text):
        place = _place_from(text)
        speaker.say(random.choice(config.ACKS))
        r = run_tool("get_weather", {"location": place} if place else {}, speaker)
        if r.display:
            state.show_panel(*r.display)
        if r.speak:
            speaker.say(r.speak)
        reply = r.speak or "I could not get the weather."
    elif _TIME.search(text):
        reply = f"It's {now.hour % 12 or 12}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}, sir."
        speaker.say(reply)
    elif _DATE.search(text):
        reply = f"It's {now.strftime('%A')}, the {_ordinal(now.day)} of {now.strftime('%B')}."
        speaker.say(reply)
    else:
        return False
    print("[time] fast path: language model skipped")
    messages.append({"role": "assistant", "content": reply})
    return True


# ---------------------------------------------------------------- the normal turn
def respond(messages: list, speaker) -> None:
    """Run one user turn. The last round has no tools, so the model must answer instead of looping."""
    max_sentences = getattr(config, "MAX_SENTENCES", 4)
    mode = config.STREAM_SPEECH      # False = think, breathe, speak | "sentence" | True = comma-level
    for rnd in range(config.MAX_TOOL_ROUNDS + 1):
        last = rnd == config.MAX_TOOL_ROUNDS
        state.set_status("thinking", "")
        full: list[str] = []
        first_token: list = [None]
        tool_started = [False]
        stop = threading.Event()
        t0 = time.time()
        pieces: list[str] = []
        said = [0]

        def speak_pending():
            for p in pieces[said[0]:]:
                speaker.say(p)
            said[0] = len(pieces)

        def tokens():
            """Yield only speakable text; never let '<tool_call>' reach the speaker."""
            pending, in_tool = "", False
            for chunk in model.stream(messages, None if last else TOOLS, stop):
                if first_token[0] is None:
                    first_token[0] = time.time() - t0
                full.append(chunk)
                if in_tool:
                    continue
                pending += chunk
                if TAG in pending:
                    before = pending.split(TAG, 1)[0]
                    in_tool, pending = True, ""
                    tool_started[0] = True
                    speak_pending()                    # sentences already finished: say them right now
                    if before.strip():
                        yield before.rstrip() + "\n"   # flush: the acknowledgement is spoken right now
                    continue
                k = next((k for k in range(len(TAG) - 1, 0, -1) if pending.endswith(TAG[:k])), 0)
                out, pending = pending[:len(pending) - k], pending[len(pending) - k:]
                if out:
                    yield out
            if pending and not in_tool:
                yield pending

        for piece in sentences(tokens(), split_first_on_comma=(mode is True)):
            piece = clean_for_speech(piece)
            if not piece or len(pieces) >= max_sentences:
                continue
            pieces.append(piece)
            if len(pieces) >= max_sentences:
                stop.set()                   # enough said: stop the model (saves seconds on long answers)
            if mode or tool_started[0]:      # speak now: streaming mode, or the "one moment" before a tool
                speak_pending()
        speak_pending()                      # generation finished: speak the rest (after the breather)

        text = "".join(full)
        spoken = " ".join(pieces) if pieces else text.split(TAG, 1)[0].strip()
        calls = [] if last else parse_calls(text)
        print(f"[time] model round {rnd + 1}{' (final, no tools)' if last else ''}: first token "
              f"{(first_token[0] or 0):.1f}s, total {time.time() - t0:.1f}s, {len(text)} chars"
              f"{', tool calls: ' + ', '.join(n for n, _ in calls) if calls else ''}")

        if not calls:
            if not pieces:                  # never end a turn in silence
                speaker.say(random.choice(config.GIVE_UP))
            messages.append({"role": "assistant", "content": spoken})
            return

        if not pieces and any(wants_ack(n) for n, _ in calls):
            speaker.say(random.choice(config.ACKS))   # "Certainly, sir." while the tool works

        messages.append({"role": "assistant", "content": spoken, "tool_calls": [
            {"type": "function", "function": {"name": n, "arguments": a}} for n, a in calls]})
        results = []
        for name, args in calls:
            t1 = time.time()
            r = run_tool(name, args, speaker)
            print(f"[time] tool {name}: {time.time() - t1:.1f}s")
            if r.display:
                state.show_panel(*r.display)
            if r.speak:
                speaker.say(r.speak)
            messages.append({"role": "tool", "content": r.text})
            results.append(r)

        if all(r.final for r in results):   # tool already showed + said everything
            messages.append({"role": "assistant",
                             "content": " ".join(r.speak for r in results if r.speak) or "Done."})
            return