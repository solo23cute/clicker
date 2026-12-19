"""Free news headlines for Clicker using RSS feeds. No API key is needed."""

import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

_TOPICS = {
    "world": "world news",
    "tech": "technology news",
    "technology": "technology news",
    "science": "science news",
    "business": "business news",
    "health": "health news",
    "sports": "sports news",
    "entertainment": "entertainment news",
    "local": "local news",
}


def feed_url(topic="", category=""):
    query = " ".join(str(topic or "").split()).strip()
    if not query and category:
        query = _TOPICS.get(str(category).strip().lower(), str(category).strip())
    if query:
        return "https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en" % urllib.parse.quote(query)
    return "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"


def parse_rss(xml_text, limit=6):
    """Parse RSS 2.0 or Atom XML and return a list of news items."""
    items = []
    root = ET.fromstring(xml_text)
    # RSS 2.0
    for node in root.iter():
        tag = node.tag.split("}")[-1].lower()
        if tag in ("item", "entry"):
            title = ""
            link = ""
            published = ""
            source = ""
            for child in node:
                ctag = child.tag.split("}")[-1].lower()
                if ctag == "title":
                    title = " ".join((child.text or "").split())
                elif ctag == "link":
                    link = (child.text or "").strip() or child.attrib.get("href", "").strip()
                elif ctag in ("pubdate", "published", "updated", "date"):
                    published = (child.text or "").strip()
                elif ctag == "source":
                    source = " ".join((child.text or "").split())
            if not title:
                continue
            when = ""
            if published:
                try:
                    when = parsedate_to_datetime(published).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    when = published[:24]
            lowered = title.lower()
            if not source and " - " in title:
                title, source = title.rsplit(" - ", 1)
                title = title.strip()
                source = source.strip()
            items.append({"title": title, "link": link, "source": source, "when": when})
            if len(items) >= max(1, min(20, int(limit or 6))):
                break
    return items


def get_news(topic="", category="", limit=6, fetch=None):
    url = feed_url(topic, category)
    fetch = fetch or _fetch
    try:
        xml_text = fetch(url)
    except Exception as exc:
        return "Could not get news right now. Check the internet connection. (%s)" % str(exc)[:120]
    try:
        items = parse_rss(xml_text, limit=limit)
    except Exception as exc:
        return "The news feed sent a reply Clicker could not read. (%s)" % str(exc)[:120]
    if not items:
        label = topic or category or "top stories"
        return "No news found for %s right now." % label
    label = topic or category or "top stories"
    lines = ["Latest news for %s:" % label]
    for index, item in enumerate(items, 1):
        bits = []
        if item.get("source"):
            bits.append(item["source"])
        if item.get("when"):
            bits.append(item["when"])
        extra = (" (" + " | ".join(bits) + ")") if bits else ""
        lines.append("%d. %s%s" % (index, item["title"], extra))
        if item.get("link"):
            lines.append("   %s" % item["link"])
    lines.append("Use open_webpage on a link to read the full story.")
    return "\n".join(lines)


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=12) as res:
        return res.read().decode("utf-8", "replace")


def execute_news(args):
    return get_news(topic=args.get("topic", "") or args.get("query", ""),
                    category=args.get("category", ""), limit=args.get("limit", 6))
