"""Page cache: download once, keep the text as a .txt file, and read only the relevant parts.

    cache/tmp/     working copies for the current turn (wiped at startup)
    cache/pages/   copies kept from earlier turns (reused until CACHE_TTL_HOURS, trimmed by age/size)

Background threads only DOWNLOAD (network I/O). Text extraction is CPU work, so it happens on demand
in the calling thread, never while the language model is generating.
"""
import hashlib
import html as htmllib
import os
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass
from pathlib import Path

import requests
import trafilatura

import config

ROOT = Path(__file__).resolve().parent.parent / config.CACHE_DIR
TMP, PAGES = ROOT / "tmp", ROOT / "pages"
_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
_MAX_BYTES = 2_000_000
_BLOCKED = {401, 403, 406, 429, 503}
_pool = ThreadPoolExecutor(max_workers=3)
_inflight: dict[str, Future] = {}
_lock = threading.Lock()


@dataclass
class Page:
    url: str
    title: str
    text: str
    fetched: float = 0.0


@dataclass
class Raw:
    html: str = ""
    pdf: bool = False


# ---------------------------------------------------------------- urls / files
_ARXIV = re.compile(r"https?://(?:www\.)?arxiv\.org/(?:pdf|abs)/([^?#]+?)(?:v\d+)?(?:\.pdf)?$")


def normalize_url(url: str) -> str:
    """arXiv PDFs are slow to parse; the abstract page is fast and is what we want for speech."""
    url = url.strip()
    m = _ARXIV.match(url)
    return f"https://arxiv.org/abs/{m.group(1)}" if m else url


def _is_pdf_url(url: str) -> bool:
    return url.lower().split("?")[0].endswith(".pdf")


def _name(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16] + ".txt"


def _write(path: Path, url: str, title: str, text: str) -> Page:
    path.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()
    part = path.with_suffix(".part")
    title = " ".join(title.split())
    part.write_text(f"url: {url}\ntitle: {title}\nfetched: {now}\n\n{text}", encoding="utf-8")
    os.replace(part, path)  # atomic: readers never see half a file
    return Page(url, title, text, now)


def _read(path: Path) -> Page | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    head, _, body = raw.partition("\n\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    try:
        fetched = float(meta.get("fetched", 0))
    except ValueError:
        fetched = 0.0
    return Page(meta.get("url", ""), meta.get("title", ""), body, fetched)


def cached(url: str) -> Page | None:
    """Return the page from tmp/ or (if still fresh) pages/, else None."""
    name = _name(normalize_url(url))
    for folder in (TMP, PAGES):
        page = _read(folder / name)
        if page and (folder is TMP or time.time() - page.fetched < config.CACHE_TTL_HOURS * 3600):
            return page
    return None


# ---------------------------------------------------------------- download (network only)
def _fallback_fetch(url: str) -> str | None:
    """trafilatura's own downloader sometimes gets through when plain requests is blocked."""
    try:
        from trafilatura.settings import use_config
        cfg = use_config()
        cfg.set("DEFAULT", "DOWNLOAD_TIMEOUT", str(config.FETCH_TIMEOUT_S))
        return trafilatura.fetch_url(url, config=cfg)
    except Exception:
        return None


def _download(url: str) -> Raw:
    deadline = time.time() + config.FETCH_TIMEOUT_S * 2
    try:
        r = requests.get(url, headers=_HEADERS, timeout=config.FETCH_TIMEOUT_S, stream=True)
        r.raise_for_status()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in _BLOCKED:
            html = _fallback_fetch(url)
            if html:
                return Raw(html=html)
        raise
    if "pdf" in r.headers.get("content-type", "").lower() or _is_pdf_url(url):
        r.close()
        return Raw(pdf=True)
    body = b""
    for chunk in r.iter_content(65536):
        body += chunk
        if len(body) >= _MAX_BYTES or time.time() > deadline:
            break
    r.close()
    return Raw(html=body.decode(r.encoding or "utf-8", errors="replace"))


# ---------------------------------------------------------------- extract (CPU) + write file
def _extract(html: str, url: str) -> str:
    kw = dict(url=url, include_comments=False, include_tables=False)
    text = None
    try:
        text = trafilatura.extract(html, no_fallback=True, **kw)  # fast path
    except TypeError:
        pass
    return text or trafilatura.extract(html, **kw) or ""         # slower retry with fallbacks


def _process(url: str, raw: Raw) -> Page:
    if raw.pdf:
        return _write(TMP / _name(url), url, url,
                      "This link is a PDF, which is not read in full. Prefer its abstract or a news article.")
    text = _extract(raw.html, url).strip()
    if not text:
        raise ValueError("no readable text on that page")
    m = re.search(r"<title[^>]*>(.*?)</title>", raw.html, re.I | re.S)
    title = htmllib.unescape(m.group(1)) if m else ""
    return _write(TMP / _name(url), url, title, text)


# ---------------------------------------------------------------- public API
def load(url: str, timeout: float | None = None) -> Page:
    """Cached copy if there is one; else use the background download; else download now."""
    url = normalize_url(url)
    page = cached(url)
    if page:
        return page
    wait = timeout if timeout is not None else config.FETCH_TIMEOUT_S * 2 + 2
    with _lock:
        fut = _inflight.pop(url, None)
    if fut is None:
        raw = _download(url)
    else:
        try:
            raw = fut.result(timeout=wait)
        except FuturesTimeout:
            with _lock:
                _inflight.setdefault(url, fut)  # still downloading: keep it for later
            raise TimeoutError("the page is taking too long to download") from None
    return _process(url, raw)


def is_ready(url: str) -> bool:
    """True if reading this page will be quick (on disk, or its download has finished)."""
    url = normalize_url(url)
    if cached(url):
        return True
    with _lock:
        fut = _inflight.get(url)
    return bool(fut and fut.done() and not fut.exception())


def prefetch(urls) -> None:
    """Start downloading pages in background threads (network only, no CPU-heavy work)."""
    for u in urls:
        u = normalize_url(u)
        if _is_pdf_url(u) or cached(u):
            continue
        with _lock:
            if u not in _inflight:
                _inflight[u] = _pool.submit(_download, u)


# ---------------------------------------------------------------- choose what the model reads
_WORD = re.compile(r"[a-z0-9]{3,}")
_STOP = set("""the and for are but not you all can had her was one our out has have this that with from they
been said each which their will what when where who how why about into than then them these those your just
like also more some such only over very tell give need want know please read page article""".split())


def select(text: str, focus: str = "", limit: int | None = None) -> str:
    """Return the opening plus the chunks that best match `focus`, within `limit` characters."""
    limit = limit or config.PAGE_CHARS
    if len(text) <= limit:
        return text
    chunks, cur = [], ""
    for para in (p.strip() for p in text.split("\n")):
        if not para:
            continue
        if cur and len(cur) + len(para) > 500:
            chunks.append(cur)
            cur = para
        else:
            cur = f"{cur} {para}".strip()
    if cur:
        chunks.append(cur)
    chunks = [c[:700] for c in chunks]

    words = {w for w in _WORD.findall(focus.lower()) if w not in _STOP}
    if not words:
        return " ".join(chunks)[:limit]

    def score(c: str) -> int:
        lc = c.lower()
        return sum(min(lc.count(w), 3) for w in words)

    chosen, used = [0], len(chunks[0])          # always keep the opening
    for i in sorted(range(1, len(chunks)), key=lambda i: (-score(chunks[i]), i)):
        if score(chunks[i]) == 0:
            break
        if used + len(chunks[i]) <= limit:
            chosen.append(i)
            used += len(chunks[i])
    return "\n\n".join(chunks[i] for i in sorted(chosen))[:limit + 200]


# ---------------------------------------------------------------- housekeeping
def init() -> None:
    """Call once at startup: create folders, drop leftovers from a crash, trim old/oversized cache."""
    TMP.mkdir(parents=True, exist_ok=True)
    PAGES.mkdir(parents=True, exist_ok=True)
    for p in TMP.iterdir():
        p.unlink(missing_ok=True)
    cutoff = time.time() - config.CACHE_MAX_AGE_DAYS * 86400
    files = sorted(PAGES.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    for p in list(files):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
            files.remove(p)
    total = sum(p.stat().st_size for p in files)
    while files and total > config.CACHE_MAX_MB * 1_000_000:
        p = files.pop(0)
        total -= p.stat().st_size
        p.unlink(missing_ok=True)


def finish_turn() -> None:
    """End of a turn: working copies move into the cache (KEEP_CACHE) or are deleted."""
    with _lock:
        for u, f in list(_inflight.items()):
            if f.done():
                _inflight.pop(u, None)      # free downloaded-but-unused pages
    if not TMP.exists():
        return
    for p in TMP.glob("*.txt"):
        try:
            if config.KEEP_CACHE:
                PAGES.mkdir(parents=True, exist_ok=True)
                os.replace(p, PAGES / p.name)
            else:
                p.unlink()
        except OSError:
            pass
