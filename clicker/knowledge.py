"""Local document knowledge base for Clicker, like the RAG memory in Jarvis projects.

Documents are saved in Clicker's data folder and searched with a small TF-IDF
ranker. No cloud service and no extra package are needed.
"""

import json
import math
import os
import re
import threading
import uuid
from collections import Counter
from datetime import datetime

from .config import data_dir

_LOCK = threading.RLock()
_TEXT_EXT = (".txt", ".md", ".markdown", ".rst", ".py", ".js", ".ts", ".tsx", ".jsx",
             ".json", ".csv", ".tsv", ".html", ".htm", ".xml", ".yaml", ".yml", ".log", ".ini")


def knowledge_path():
    override = (os.environ.get("CLICKER_KNOWLEDGE") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "knowledge.json")


def _now():
    return datetime.now().replace(microsecond=0).isoformat()


def _load():
    try:
        with open(knowledge_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("documents"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"documents": []}


def _save(data):
    path = knowledge_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _words(text):
    return [w for w in re.findall(r"[a-z0-9][a-z0-9_'-]{1,}", str(text or "").lower()) if len(w) > 1]


def _clean_text(text, limit=400000):
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()[:limit]


def _strip_html(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", text)


def add_text(text, title="", source=""):
    text = _clean_text(text)
    if not text:
        raise ValueError("The document text is empty.")
    title = " ".join(str(title or "").split())[:120] or "Untitled note"
    source = " ".join(str(source or "").split())[:260] or "typed"
    entry = {
        "id": "k" + uuid.uuid4().hex[:8],
        "title": title,
        "source": source,
        "added": _now(),
        "chars": len(text),
        "text": text,
    }
    with _LOCK:
        data = _load()
        data["documents"].append(entry)
        if len(data["documents"]) > 300:
            data["documents"] = data["documents"][-300:]
        _save(data)
    return {k: v for k, v in entry.items() if k != "text"}


def add_file(path, title=""):
    raw = str(path or "").strip()
    if not raw:
        raise ValueError("Give a file path to learn.")
    path_obj = os.path.abspath(os.path.expanduser(os.path.expandvars(raw)))
    if not os.path.isfile(path_obj):
        raise ValueError("That file does not exist: %s" % raw)
    ext = os.path.splitext(path_obj)[1].lower()
    if ext not in _TEXT_EXT:
        raise ValueError("Clicker can learn text files like .txt, .md, .py, .js, .json, .csv, .html, .xml and .yaml. "
                         "This file type is %s." % (ext or "unknown"))
    try:
        with open(path_obj, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as exc:
        raise ValueError("Clicker could not read that file: %s" % exc)
    if ext in (".html", ".htm"):
        text = _strip_html(text)
    if not _clean_text(text):
        raise ValueError("That file has no readable text.")
    label = str(title or "").strip() or os.path.basename(path_obj)
    return add_text(text, title=label, source=path_obj)


def list_documents(limit=50):
    with _LOCK:
        docs = _load()["documents"]
    out = [{k: v for k, v in doc.items() if k != "text"} for doc in docs[-max(1, int(limit or 50)):]]
    out.reverse()
    return out


def delete_document(key):
    key = str(key or "").strip().lower()
    if not key:
        return None
    with _LOCK:
        data = _load()
        for index, doc in enumerate(data["documents"]):
            if key in (doc.get("id", "").lower(), doc.get("title", "").lower()):
                removed = data["documents"].pop(index)
                _save(data)
                return {"id": removed.get("id"), "title": removed.get("title")}
        for index, doc in enumerate(data["documents"]):
            if key in doc.get("title", "").lower() or key in doc.get("source", "").lower():
                removed = data["documents"].pop(index)
                _save(data)
                return {"id": removed.get("id"), "title": removed.get("title")}
    return None


def clear_documents():
    with _LOCK:
        data = _load()
        count = len(data["documents"])
        data["documents"] = []
        _save(data)
    return count


def _excerpt(text, terms, width=280):
    low = text.lower()
    position = -1
    for term in terms:
        position = low.find(term)
        if position >= 0:
            break
    if position < 0:
        return " ".join(text[:width].split())
    start = max(0, position - width // 3)
    end = min(len(text), position + width)
    snippet = " ".join(text[start:end].split())
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return snippet


def search(query, limit=5):
    terms = list(dict.fromkeys(_words(query)))
    if not terms:
        return []
    with _LOCK:
        docs = list(_load()["documents"])
    if not docs:
        return []
    tokenized = [Counter(_words(doc.get("text", ""))) for doc in docs]
    total = len(docs)
    average_len = sum(sum(c.values()) for c in tokenized) / float(total) or 1.0
    doc_freq = {term: sum(1 for c in tokenized if term in c) for term in terms}
    scored = []
    for index, doc in enumerate(docs):
        counts = tokenized[index]
        length = sum(counts.values()) or 1
        score = 0.0
        matched = []
        for term in terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            # Small partial match helps when the user remembers only part of a word.
            if tf == 0:
                continue
            matched.append(term)
            idf = math.log(1.0 + (total - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            score += (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * length / average_len)) * idf
        if not matched:
            hay = doc.get("title", "").lower() + " " + doc.get("source", "").lower()
            if any(term in hay for term in terms):
                score = 0.5
                matched = [term for term in terms if term in hay]
        if score > 0:
            scored.append((score, index, doc, matched))
    scored.sort(key=lambda row: row[0], reverse=True)
    results = []
    try:
        count = max(1, min(20, int(limit or 5)))
    except (TypeError, ValueError):
        count = 5
    for score, _, doc, matched in scored[:count]:
        results.append({
            "id": doc.get("id", ""),
            "title": doc.get("title", ""),
            "source": doc.get("source", ""),
            "score": round(score, 2),
            "excerpt": _excerpt(doc.get("text", ""), matched),
        })
    return results


def stats():
    with _LOCK:
        docs = _load()["documents"]
    return {"documents": len(docs), "chars": sum(int(doc.get("chars", 0) or 0) for doc in docs)}


def format_results(results):
    if not results:
        return "No matching knowledge found. Add a document with knowledge action add_file or add_text first."
    lines = []
    for index, item in enumerate(results, 1):
        lines.append("%d. %s [%s]\n   Source: %s\n   %s" % (
            index, item["title"], item["id"], item["source"], item["excerpt"]))
    return "\n".join(lines)


def execute_knowledge(args):
    action = str(args.get("action") or "search").strip().lower()
    if action in ("add_file", "learn_file", "ingest_file", "file", "learn", "add_document"):
        entry = add_file(args.get("path", ""), args.get("title", ""))
        return "Learned %s (%s), %d characters. Ask me to search your knowledge base any time." % (
            entry["title"], entry["id"], entry["chars"])
    if action in ("add_text", "note", "text", "save"):
        entry = add_text(args.get("text", ""), args.get("title", ""), args.get("source", "typed"))
        return "Saved to the knowledge base: %s (%s)." % (entry["title"], entry["id"])
    if action in ("search", "find", "ask", "query"):
        results = search(args.get("query", ""), args.get("limit", 5))
        if not results:
            return "No matching knowledge found for '%s'." % str(args.get("query", ""))[:80]
        return "Knowledge results for '%s':\n%s" % (str(args.get("query", ""))[:80], format_results(results))
    if action in ("list", "documents", "all"):
        docs = list_documents(args.get("limit", 50))
        if not docs:
            return "The knowledge base is empty. Add a file with knowledge action add_file."
        lines = ["Knowledge documents (%d):" % len(docs)]
        for doc in docs:
            lines.append("- %s [%s] %s (%d chars)" % (doc["title"], doc["id"], doc["source"], doc.get("chars", 0)))
        return "\n".join(lines)
    if action in ("delete", "remove", "forget"):
        removed = delete_document(args.get("id", "") or args.get("title", "") or args.get("query", ""))
        return ("Deleted knowledge document: %s" % removed["title"]) if removed else "No matching knowledge document found."
    if action in ("clear", "reset"):
        count = clear_documents()
        return "Cleared %d knowledge documents." % count
    if action == "stats":
        info = stats()
        return "Knowledge base: %d documents, %d characters." % (info["documents"], info["chars"])
    return "Unknown knowledge action. Use add_file, add_text, search, list, delete, clear or stats."
