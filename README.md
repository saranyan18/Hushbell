# Butler: voice assistant

Mic or keyboard -> Whisper (GPU) -> small local LLM (transformers, tool calling) -> Kokoro TTS -> speaker.
Chit-chat is voice only. Task results (e.g. weather) open a dashboard AND are read aloud.

## Setup
    pip install -r requirements.txt
    python main.py
First run downloads the model (~8 GB). Low VRAM? Set QUANT = "4bit" in config.py and `pip install bitsandbytes`.

## Feel of the conversation (config.py)
    END_SILENCE_S      pause needed before the butler thinks you are done (raise if he cuts you off)
    CONTINUE_WAIT_S    extra patience when you sound mid-sentence ("and...", "um...")
    REPLY_BREATH_S     breather before he starts speaking
    SENTENCE_PAUSE_S   gap between sentences
    VOICE_SPEED        1.0 default; 0.95 is calmer
    STREAM_SPEECH      True = speak while the model is still generating (old behaviour)

## Layout
    main.py              starts the window (main thread) + the agent loop (worker thread)
    config.py            everything tunable + the butler's personality (SYSTEM)
    audio/stt.py         mic capture, patient end-of-turn detection, Whisper, typed input
    audio/tts.py         Speaker: Kokoro, breath before speaking, sentence pauses
    agent/cache.py       page cache: download once -> .txt file -> read only relevant parts
    agent/model.py       loads the model + streams text (only file tied to the runtime)
    agent/llm.py         generate -> breathe -> speak, tool rounds, dashboards
    agent/tools/         one file per tool (web, papers, clock, weather)
    ui/window.py         small status window + type box
    ui/panels/           one file per dashboard (weather)

## Adding a tool
    from .registry import tool, ToolResult

    @tool("my_tool", "What it does.", {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]})
    def my_tool(speaker, x: str):
        return "text for the LLM"                      # LLM then writes the spoken reply
        # or: return ToolResult(text=..., speak="Read this aloud", display=("weather", data), final=True)

Add the module to the import line in `agent/tools/__init__.py`.

## Adding a dashboard
Create `ui/panels/mypanel.py` with `@panel("mykind") def render(win, data): ...` (see weather.py),
import it at the bottom of `ui/panels/__init__.py`, and return `display=("mykind", data)` from a tool.

## Reading the web fast
- After a search the top results are downloaded in the background into `cache/tmp/*.txt`.
- `read_page` hands the model only the opening + the chunks matching its `focus`, not the whole page.
- After each turn the files move to `cache/pages/` (set KEEP_CACHE = False to delete them instead).
- Repeat reads of a kept page are instant until CACHE_TTL_HOURS; old/large caches are trimmed at startup.
- `search_papers` reads abstracts from arXiv / Semantic Scholar instead of parsing PDFs.

## When the internet part misbehaves
    python diagnose.py
tests search, page download, text extraction, arXiv and weather one by one, with timings and exact errors.
While the butler runs, the terminal prints `[time]` lines (listening, model rounds, each tool, when speech starts)
so you can see where time goes.

## GPU
Whisper, the language model and the voice all run on the GPU through torch. On an 8 GB card the model loads
in 4-bit automatically (QUANT = "auto"); the terminal prints [stt] / [model] / [tts] / [gpu] lines at startup.
Check live usage with `nvidia-smi` in another terminal.
