"""Deep research agent for Clicker: several web searches, read the best pages, save a report with sources."""

import os
import re
from datetime import datetime
from pathlib import Path

from .config import output_dir

_URL_RE = re.compile(r"https?://[^\s)>\]]+")


def _clean_url(url):
    return str(url or "").strip().rstrip(".,;:!?)" )[:500]


def _urls_from_search(text, limit=3):
    seen = []
    for match in _URL_RE.findall(str(text or "")):
        url = _clean_url(match)
        if not url:
            continue
        if any(host in url for host in ("google.com/search", "bing.com/search", "duckduckgo.com")):
            continue
        if url not in seen:
            seen.append(url)
        if len(seen) >= limit:
            break
    return seen


def _slug(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return (slug or "research")[:60]


def build_queries(topic, depth=2):
    topic = " ".join(str(topic or "").split()).strip()
    if not topic:
        raise ValueError("Give a research topic first.")
    queries = [topic, topic + " explained", topic + " latest news and updates"]
    if int(depth or 2) >= 3:
        queries.extend([topic + " pros and cons", topic + " official documentation or guide"])
    return queries[: max(2, min(6, int(depth or 2) + 2))]


def deep_research(topic, cfg=None, depth=2, search_fn=None, page_fn=None, save_dir=None):
    """Research a topic from several web searches and save a Markdown report with links."""
    queries = build_queries(topic, depth)
    if search_fn is None:
        from . import tools
        search_fn = lambda q: tools.web_search(q, cfg=cfg)
    if page_fn is None:
        from . import tools
        page_fn = lambda url: tools.open_webpage(url, max_chars=3500)

    sources = []
    seen_urls = set()
    search_lines = []
    for query in queries:
        try:
            result = search_fn(query)
        except Exception as exc:
            result = "Search failed: %s" % str(exc)[:160]
        search_lines.append("### Search: %s\n\n%s\n" % (query, str(result or "").strip()[:4000]))
        for url in _urls_from_search(result, limit=2):
            if url in seen_urls:
                continue
            seen_urls.add(url)
            page_text = ""
            try:
                page_text = str(page_fn(url) or "")
            except Exception as exc:
                page_text = "Could not read this page: %s" % str(exc)[:160]
            sources.append({"url": url, "text": " ".join(page_text.split())[:3000]})
            if len(sources) >= max(3, min(8, int(depth or 2) * 2 + 1)):
                break
        if len(sources) >= max(3, min(8, int(depth or 2) * 2 + 1)):
            break

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    base = Path(save_dir) if save_dir else Path(output_dir("projects", cfg)) / "Research"
    base.mkdir(parents=True, exist_ok=True)
    filename = "%s_%s.md" % (_slug(topic), datetime.now().strftime("%Y%m%d_%H%M%S"))
    path = base / filename

    lines = ["# Research report: %s" % " ".join(str(topic).split()), "", "Generated: %s" % stamp, "",
             "## Search results", ""]
    lines.extend(search_lines)
    lines.extend(["", "## Sources read", ""])
    if not sources:
        lines.append("No pages could be opened. Check the internet connection or try again.")
    for index, source in enumerate(sources, 1):
        lines.append("### Source %d: %s" % (index, source["url"]))
        lines.append("")
        lines.append(source["text"] or "No readable text on this page.")
        lines.append("")
        lines.append("Link: %s" % source["url"])
        lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("Summarize the key points above and keep the source links so the user can check them.")
    report = "\n".join(lines).strip() + "\n"
    path.write_text(report, encoding="utf-8")

    summary = ["Research report saved to %s" % path, "Topic: %s" % " ".join(str(topic).split()),
               "Searches: %d | Pages read: %d" % (len(queries), len(sources))]
    for index, source in enumerate(sources[:5], 1):
        summary.append("Source %d: %s" % (index, source["url"]))
    if not sources:
        summary.append("No source pages opened. The report has the search results only.")
    summary.append("Searches and page text are in the report. Read it with read_file or share it with share_folder.")
    return "\n".join(summary)


def execute_research(args, cfg=None):
    return deep_research(args.get("topic", "") or args.get("query", ""), cfg=cfg,
                         depth=args.get("depth", 2), save_dir=args.get("save_dir") or None)
