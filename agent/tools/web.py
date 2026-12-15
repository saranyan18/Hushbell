"""Web tools. search_web = search (parallel providers, timeouts, fallback) + excerpts from the top pages,
in ONE tool call, so the model usually answers after a single round."""
import json
import random
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from urllib.parse import parse_qs, urlparse

import requests
from ddgs import DDGS

import config
from agent import cache
from ui.state import state
from .registry import tool

_pool = ThreadPoolExecutor(max_workers=4)
_NEWSY = re.compile(r"\b(news|latest|today|current|currently|headlines?|breaking|recent|recently|"
                    r"happening|announced|this week|this month|updates?)\b", re.I)


def _engine():
    try:
        return DDGS(timeout=8)
    except TypeError:
        return DDGS()


def _region() -> str:
    return getattr(config, "SEARCH_REGION", "wt-wt")


def _ddg(query: str, n: int) -> list[dict]:
    return [{"title": r.get("title", ""), "href": r.get("href", ""), "body": r.get("body", "")}
            for r in _engine().text(query, region=_region(), max_results=n)]


def _ddg_news(query: str, n: int) -> list[dict]:
    """DuckDuckGo's news index: real, recent articles (the text index gives Wikipedia for 'current news')."""
    out = [{"title": r.get("title", ""), "href": r.get("url", ""), "body": r.get("body", "")}
           for r in _engine().news(query, region=_region(), max_results=n)]
    return [r for r in out if r["href"]]


def _bing_news(query: str, n: int) -> list[dict]:
    """Bing News RSS (no key). Links go through a redirect; the real URL is in ?url=..."""
    r = requests.get("https://www.bing.com/news/search", params={"q": query, "format": "rss"},
                     headers=cache._HEADERS, timeout=8)
    r.raise_for_status()
    out = []
    for item in ET.fromstring(r.content).iter("item"):
        link = item.findtext("link") or ""
        real = parse_qs(urlparse(link).query).get("url", [link])[0]
        out.append({"title": item.findtext("title") or "", "href": real,
                    "body": re.sub(r"<[^>]+>", "", item.findtext("description") or "")})
        if len(out) >= n:
            break
    return out


def _race(fns, query: str, n: int):
    """Run providers in parallel and return the first non-empty result list (plus any errors)."""
    futs = {_pool.submit(fn, query, n): fn for fn in fns}
    pending, errors = set(futs), []
    deadline = time.time() + config.SEARCH_TIMEOUT_S
    while pending and time.time() < deadline:
        done, pending = wait(pending, timeout=max(0.1, deadline - time.time()), return_when=FIRST_COMPLETED)
        for f in done:
            name = futs[f].__name__
            try:
                if f.result():
                    return f.result(), name, errors
                errors.append(f"{name}: no results")
            except Exception as e:
                errors.append(f"{name}: {type(e).__name__} {e}")
    for f in pending:
        errors.append(f"{futs[f].__name__}: timed out")
    return [], "", errors


def _search(query: str, n: int = 5) -> list[dict]:
    """News-like queries race the news indexes; other queries use normal search first."""
    groups = [[_ddg_news, _bing_news], [_ddg]] if _NEWSY.search(query) else [[_ddg], [_bing_news]]
    t0, errors = time.time(), []
    for group in groups:
        results, name, errs = _race(group, query, n)
        if results:
            print(f"[time] search via {name}: {len(results)} results in {time.time() - t0:.1f}s")
            return results
        errors += errs
    print("[search] all providers failed ->", "; ".join(errors))
    return []


@tool(
    "search_web",
    "Search the web for news and current information. Results include excerpts from the top pages.",
    {"type": "object",
     "properties": {"query": {"type": "string", "description": "2 to 6 keywords, e.g. 'AI chip export news'"}},
     "required": ["query"]},
    ack=False,
)
def search_web(speaker, query: str) -> str:
    speaker.say(random.choice([
        "Allow me a moment to look into that.",
        "Searching now, sir.",
        "One moment, I shall consult the web.",
    ]))
    state.set_status("searching", f'"{query}"')
    results = _search(query)
    if not results:
        state.set_status("searching", "No results")
        return "The search returned nothing (the internet may be unreachable). Tell the user honestly."

    state.set_status("searching", f"{len(results)} results found")
    top = results[:config.PREFETCH]
    cache.prefetch([r["href"] for r in top])           # download the top pages in parallel
    speaker.say(f"{len(results)} results found. Reading the top ones.")

    deadline = time.time() + config.AUTO_READ_WAIT_S
    out = []
    for r in results:
        item = {"title": r["title"], "url": r["href"], "snippet": r["body"]}
        if r in top:
            t0 = time.time()
            try:
                page = cache.load(r["href"], timeout=max(0.2, deadline - time.time()))
                item["excerpt"] = cache.select(page.text, query, limit=config.EXCERPT_CHARS)
                print(f"[time] page {urlparse(r['href']).netloc}: {time.time() - t0:.1f}s, {len(page.text)} chars")
            except Exception as e:
                print(f"[time] page {urlparse(r['href']).netloc} skipped after {time.time() - t0:.1f}s: "
                      f"{type(e).__name__} {e}")
        out.append(item)
    return json.dumps(out)


@tool(
    "read_page",
    "Read one web page in more detail. Set 'focus' to what you want to know from it so only the relevant "
    "parts are returned; call again with a different focus to read other parts.",
    {"type": "object",
     "properties": {"url": {"type": "string"},
                    "focus": {"type": "string", "description": "What you need from this page"}},
     "required": ["url"]},
    ack=False,
)
def read_page(speaker, url: str, focus: str = "") -> str:
    if not cache.is_ready(url):                       # stay quiet when it is already on disk
        speaker.say("Let me read through that.")
    state.set_status("searching", f"Reading {urlparse(url).netloc}")
    try:
        page = cache.load(url)
    except Exception as e:
        return f"Could not read that page ({type(e).__name__}: {e}). Try another result or answer from the snippets."
    body = cache.select(page.text, focus)
    note = ""
    if len(body) < len(page.text):
        note = (f"\n[{len(page.text)} characters in total; "
                "call read_page again with a different focus to read other parts]")
    return f"{page.title}\n{body}{note}"