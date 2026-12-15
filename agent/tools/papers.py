"""Scientific papers: arXiv (primary) with Semantic Scholar as a fallback. Abstracts only: fast, no PDFs."""
import json
import random
import re
import xml.etree.ElementTree as ET
from datetime import date

import requests

from ui.state import state
from .registry import tool

_NS = {"a": "http://www.w3.org/2005/Atom"}
_STOP = {"the", "and", "for", "are", "about", "latest", "new", "newest", "recent", "papers", "paper",
         "research", "study", "studies", "any", "some", "what", "with", "from", "that", "this"}


def _terms(query: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z0-9-]{3,}", query) if w.lower() not in _STOP][:6]


def parse_arxiv(xml_text: str) -> list[dict]:
    papers = []
    for e in ET.fromstring(xml_text).findall("a:entry", _NS):
        authors = [a.findtext("a:name", "", _NS) for a in e.findall("a:author", _NS)]
        papers.append({
            "title": " ".join(e.findtext("a:title", "", _NS).split()),
            "authors": ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
            "year": (e.findtext("a:published", "", _NS) or "")[:4],
            "abstract": " ".join(e.findtext("a:summary", "", _NS).split())[:600],
            "url": e.findtext("a:id", "", _NS),
        })
    return papers


def _arxiv(query: str, latest: bool) -> list[dict]:
    terms = _terms(query)
    if not terms:
        return []
    params = {"search_query": " AND ".join(f"all:{t}" for t in terms), "max_results": 5}
    if latest:
        params.update(sortBy="submittedDate", sortOrder="descending")
    r = requests.get("https://export.arxiv.org/api/query", params=params, timeout=10)
    r.raise_for_status()
    return parse_arxiv(r.text)


def _semantic(query: str, latest: bool) -> list[dict]:
    params = {"query": " ".join(_terms(query)) or query, "limit": 5, "fields": "title,abstract,year,authors,url"}
    if latest:
        params["year"] = f"{date.today().year - 1}-"
    r = requests.get("https://api.semanticscholar.org/graph/v1/paper/search", params=params, timeout=10)
    r.raise_for_status()
    out = []
    for p in r.json().get("data", []):
        names = [a.get("name", "") for a in p.get("authors") or []]
        out.append({"title": p.get("title", ""), "year": str(p.get("year") or ""), "url": p.get("url", ""),
                    "authors": ", ".join(names[:3]) + (" et al." if len(names) > 3 else ""),
                    "abstract": (p.get("abstract") or "No abstract available.")[:600]})
    return out


@tool(
    "search_papers",
    "Search scientific papers and preprints. Fast: returns titles and abstracts. Use latest=true for the newest work.",
    {"type": "object",
     "properties": {"query": {"type": "string"}, "latest": {"type": "boolean"}},
     "required": ["query"]},
    ack=False,
)
def search_papers(speaker, query: str, latest=False) -> str:
    latest = latest in (True, "true", "True", "yes")
    speaker.say(random.choice(["Let me check the research.", "Looking through the papers now, sir.",
                               "One moment, consulting the literature."]))
    state.set_status("searching", f'Papers: "{query}"')
    papers = []
    for source in (_arxiv, _semantic):               # fallback if the first finds nothing or fails
        try:
            papers = source(query, latest)
        except Exception as e:
            print(f"[papers] {source.__name__} failed: {e}")
        if papers:
            break
    state.set_status("searching", f"{len(papers)} papers found")
    if not papers:
        return "No papers found for that query."
    speaker.say(f"{len(papers)} papers found.")
    return json.dumps(papers)
