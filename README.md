<div align="center">

<img src="assets/hushbell.svg" alt="Hushbell: a polite voice butler that lives on your GPU" width="820">

**Local speech-in · local brain · local voice-out · live web & research tools**

![python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![model](https://img.shields.io/badge/LLM-Qwen3--4B--Instruct-8A2BE2)
![stt](https://img.shields.io/badge/STT-Whisper-22C55E)
![tts](https://img.shields.io/badge/TTS-Kokoro--82M-F97316)
![local](https://img.shields.io/badge/runs-100%25%20local-3B82F6)

</div>

---

## ✨ What is Hushbell?

Hushbell is a hands-free voice assistant with the manners of a British butler. You talk, he listens, thinks, and answers out loud.
The speech recognition, the language model and the voice all run on your own machine. Only web searches touch the internet.

```
        .-""""-.
       /  .--.  \        "Good day. How may I be of service?"
      |  | () |  |
       \  '--'  /        you ──▶ 🎙️ ears ──▶ 🧠 brain ──▶ 🗣️ voice ──▶ you
        '-.__.-'                   │            │
          /||\                     │            └──▶ 🌐 tools (web, papers, weather)
         / || \                    └──▶ 🟢 live orb UI
```

## 🎬 The orb (it changes colour with his mood)

```
 loading        listening       transcribing     thinking        speaking
 (grey)         (green)         (yellow)         (purple)        (orange)

  . - .          . - .            . - .           . - .           . - .
 (  o  )   →    ( (O) )    →     ( (o)◜)    →    ( (o)◝)   →    ((( O )))
  ' - '          ' - '            ' - '           ' - '           ' - '
                 breathes         spins           spins           pulses
                 with your        while Whisper   while the       with his
                 voice            works           model works     voice
```

## 🧰 Features

| | |
|---|---|
| 🎙️ **Patient ears** | Whisper speech-to-text. If you trail off ("and... um...") he waits longer before answering. |
| 🧠 **Local brain** | Qwen3-4B-Instruct, auto-switches to 4-bit on 8 GB GPUs. |
| 🗣️ **A proper voice** | Kokoro TTS, British male by default (`bm_george`), with natural pauses and a little "breather" before he speaks. |
| ⚡ **Fast path** | Weather, time and date skip the LLM entirely for near-instant replies. |
| 🌐 **Web search** | DuckDuckGo with a Bing News RSS fallback; the top results are pre-fetched and excerpted in parallel. |
| 📚 **Research papers** | arXiv and Semantic Scholar abstracts. |
| 📄 **Page reader** | Downloads a page, caches it as text, and hands the model only the relevant chunks. |
| 🌦️ **Weather dashboard** | A pop-up window opens while he reads you the summary. |
| ⌨️ **Voice or keyboard** | Type into the window and it shares the same pipeline. |
| 🧹 **Smart memory** | Raw tool output is dropped after each turn, so the model stays fast late in a conversation. |

## 🏗️ How a turn works

```
 ┌──────────┐   audio    ┌──────────┐   text    ┌────────────┐
 │  🎙️ Mic  │ ─────────▶ │ Whisper  │ ────────▶ │ fast path? │──yes──▶ weather / time / date
 └──────────┘            └──────────┘           └─────┬──────┘                │
                                                      │no                     │
                                                      ▼                       │
                                               ┌─────────────┐                │
                                               │  Qwen3 LLM  │◀──┐            │
                                               └──────┬──────┘   │ tool       │
                                                      │          │ results    │
                                          <tool_call>?├──────────┘            │
                                                      │ (search_web,          │
                                                      │  read_page, ...)      │
                                                      ▼                       ▼
                                               ┌─────────────────────────────────┐
                                               │  Kokoro TTS ──▶ 🔊 speakers     │
                                               └─────────────────────────────────┘
```

## 📁 Project layout

```
hushbell/
├── main.py              # window on the main thread, agent loop on a worker thread
├── config.py            # every tunable setting in one place
├── diagnose.py          # tests each internet step, no mic or LLM needed
├── requirements.txt
├── assets/
│   └── hushbell.svg     # animated README banner
├── agent/
│   ├── llm.py           # turn loop, fast path, tool-call parsing, speech streaming
│   ├── model.py         # transformers backend (swap this file to change runtime)
│   ├── cache.py         # page download, extraction and relevance selection
│   ├── hardware.py      # GPU / quantisation helpers
│   └── tools/           # weather, web search, papers, time
├── audio/
│   ├── stt.py           # Whisper + patient turn-taking
│   └── tts.py           # Kokoro synth and playback threads
└── ui/
    ├── window.py        # tkinter orb, mic meter, typed input
    ├── state.py         # thread-safe shared state
    └── panels.py        # dashboard windows (weather, ...)
```

## 🚀 Quick start

```bash
git clone https://github.com/<you>/hushbell.git
cd hushbell

python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

# install PyTorch for your GPU first (https://pytorch.org/get-started/locally/)
pip install -r requirements.txt

python main.py
```

The first run downloads the models (a few GB) and caches them. After that, startup is quick.

> 💡 **Kokoro tip:** if the voice fails to start, install `espeak-ng` on your system.

### Hardware

```
 GPU VRAM     what happens (QUANT = "auto")
 ─────────    ──────────────────────────────────────────
  < 12 GB     4-bit model (~3 GB)   ← 8 GB cards are fine
  ≥ 12 GB     fp16 model (~8.5 GB)
  no GPU      runs on CPU (works, but slower)
```

## 🎛️ Tuning (`config.py`)

```python
MIC_THRESHOLD   = 0.012   # raise if noise triggers him, lower if he misses you
END_SILENCE_S   = 1.2     # pause needed before he thinks you're done
VOICE           = "bm_george"   # try bm_lewis, bf_emma, bf_isabella
VOICE_SPEED     = 0.95
STREAM_SPEECH   = False   # True = speak while still thinking (faster, less polished)
UNITS           = "metric"      # or "imperial"
HOME_LOCATION   = "Chennai"     # None = detect from IP
STT_MODEL       = "openai/whisper-small.en"   # whisper-base.en is lighter
```

The red line on the mic meter in the window is your trigger threshold, so watch it while you tune.

## 🗣️ Things to say

```
 "What's the weather in London?"        → opens the dashboard, reads the summary
 "What time is it?"                     → instant, no LLM
 "Any news on fusion energy?"           → web search + page excerpts
 "Find papers on diffusion models"      → arXiv / Semantic Scholar
 "Read that article and summarise it"   → page reader with focus
 "Goodbye"                              → he bows out politely
```

## 🩺 Troubleshooting

Run the diagnostic. It tests the internet side only, with no mic or model:

```bash
python diagnose.py
```

```
[ OK ] basic internet (wikipedia)      0.4s  HTTP 200
[ OK ] search: DuckDuckGo (ddgs)       1.2s
[FAIL] papers: Semantic Scholar        8.0s  Timeout: ...
```

Any `FAIL` line is a part of the internet your butler can't reach.

## 🧩 Under the hood

- **Models:** `Qwen/Qwen3-4B-Instruct-2507` (LLM), `openai/whisper-small.en` (STT), `hexgrad/Kokoro-82M` (TTS)
- **Threads:** UI on main, agent loop on a worker, Kokoro synth and playback on their own threads
- **Cache:** pages are kept as `.txt` in `cache/pages/` with a TTL, an age limit and a size cap
- **Swappable backend:** `agent/model.py` only needs a `stream(messages, tools, stop)` generator

## 🗺️ Ideas / roadmap

- [ ] Wake word ("Hushbell...")
- [ ] Calendar and reminders tool
- [ ] llama.cpp / GGUF backend
- [ ] More voices and personalities (a grumpy chef?)

## 📜 License

MIT, or whatever you prefer. Add a `LICENSE` file.

<div align="center">

```
  "Very good. Do call if you need me."
                         🛎️
```

</div>
