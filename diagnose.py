"""Run:  python diagnose.py
Checks every internet step separately (no microphone, no language model) and prints timings and errors."""
import time

import requests

import config
from agent import cache
from agent.tools import papers, web


def step(name, fn):
    t0 = time.time()
    try:
        out = fn()
        print(f"[ OK ] {name:<34} {time.time() - t0:5.1f}s  {out if isinstance(out, str) else ''}")
        return out
    except Exception as e:
        print(f"[FAIL] {name:<34} {time.time() - t0:5.1f}s  {type(e).__name__}: {e}")
        return None


print("Butler internet diagnosis\n")
try:
    import torch
    if torch.cuda.is_available():
        gb = torch.cuda.get_device_properties(0).total_memory / 1e9
        print(f"GPU: {torch.cuda.get_device_name(0)}, {gb:.1f} GB, torch {torch.__version__}\n")
    else:
        print(f"GPU: none visible to torch ({torch.__version__}), so the butler would run on the CPU\n")
except Exception as e:
    print("torch check failed:", e, "\n")
cache.init()
step("basic internet (wikipedia)", lambda: f"HTTP {requests.get('https://en.wikipedia.org', timeout=8).status_code}")

ddg = step("search: DuckDuckGo (ddgs)", lambda: web._ddg("quantum computing news", 5))
bing = step("search: Bing News RSS", lambda: web._bing_news("quantum computing news", 5))
for label, res in (("DuckDuckGo", ddg), ("Bing", bing)):
    if isinstance(res, list):
        print(f"       {label}: {len(res)} results; first: {res[0]['title'][:70] if res else '-'}")

results = ddg if isinstance(ddg, list) and ddg else bing if isinstance(bing, list) else []
if results:
    url = results[0]["href"]
    print("\nreading the first result:", url)
    raw = step("download page", lambda: cache._download(url))
    if raw is not None:
        page = step("extract text + write file", lambda: cache._process(url, raw))
        if page is not None:
            print(f"       title: {page.title[:70]} | {len(page.text)} characters")
            print("       relevant excerpt:", cache.select(page.text, "quantum", 300).replace("\n", " ")[:300])
else:
    print("\n(no search results, so the page download test was skipped)")

step("papers: arXiv", lambda: f"{len(papers._arxiv('quantum error correction', True))} papers")
step("papers: Semantic Scholar", lambda: f"{len(papers._semantic('quantum error correction', True))} papers")
step("weather: geocoding", lambda: str(requests.get("https://geocoding-api.open-meteo.com/v1/search",
                                                     params={"name": "London", "count": 1}, timeout=8).status_code))
print("\nIf a line says FAIL, that is the part of the internet your butler cannot reach.")
