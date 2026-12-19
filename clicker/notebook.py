"""Notes, missed calls and schedule events for Clicker.

Stored in %APPDATA%\\Clicker\\notebook.json (or CLICKER_NOTEBOOK for tests).
"""

import json
import os
import threading
import uuid
from datetime import datetime, timedelta

from .config import data_dir

_LOCK = threading.RLock()


def notebook_path():
    override = (os.environ.get("CLICKER_NOTEBOOK") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "notebook.json")


def _now():
    return datetime.now().replace(microsecond=0)


def _now_text():
    return _now().strftime("%Y-%m-%d %H:%M")


def _load():
    path = notebook_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            data.setdefault("notes", [])
            data.setdefault("events", [])
            if not isinstance(data["notes"], list):
                data["notes"] = []
            if not isinstance(data["events"], list):
                data["events"] = []
            return data
    except (OSError, ValueError):
        pass
    return {"notes": [], "events": []}


def _save(data):
    path = notebook_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _clean(value, limit=2000):
    return " ".join(str(value or "").split())[:limit]


def _parse_dt(value, end_of_day=False):
    raw = str(value or "").strip().replace("T", " ")
    if not raw:
        raise ValueError("Give a date and time like 2026-12-19 14:30.")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw[:19] if "%S" in fmt else raw, fmt)
            if fmt == "%Y-%m-%d" and end_of_day:
                dt = dt.replace(hour=23, minute=59)
            return dt
        except ValueError:
            continue
    raise ValueError("Use a date and time like 2026-12-19 14:30.")


def _when_text(value):
    raw = str(value or "").strip()
    if not raw:
        return _now_text()
    if raw.isdigit() and len(raw) >= 10:
        try:
            seconds = int(raw) / (1000.0 if len(raw) >= 13 else 1.0)
            return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")
        except (ValueError, OSError, OverflowError):
            return _now_text()
    try:
        return _parse_dt(raw).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return raw[:32]


# --- notes and missed calls ---

def add_note(text, kind="note", source="PC", when=""):
    text = _clean(text)
    if not text:
        raise ValueError("The note is empty.")
    kind = _clean(kind, 24).lower() or "note"
    if kind not in ("note", "info", "missed_call"):
        kind = "note"
    entry = {
        "id": "n" + uuid.uuid4().hex[:8],
        "text": text,
        "kind": kind,
        "source": _clean(source, 40) or "PC",
        "when": _when_text(when),
        "created": _now().isoformat(),
        "seen": kind != "missed_call",
    }
    with _LOCK:
        data = _load()
        data["notes"].append(entry)
        if len(data["notes"]) > 500:
            data["notes"] = data["notes"][-500:]
        _save(data)
    return entry


def add_missed_call(number="", name="", when="", source="phone"):
    number = _clean(number, 60)
    name = _clean(name, 80)
    if not number and not name:
        raise ValueError("A missed call needs a number or a name.")
    if name and number and number not in name:
        text = "Missed call from %s (%s)" % (name, number)
    else:
        text = "Missed call from %s" % (name or number)
    when_text = _when_text(when)
    with _LOCK:
        data = _load()
        for item in data["notes"]:
            if (item.get("kind") == "missed_call" and item.get("number", "") == number
                    and item.get("when", "") == when_text):
                return dict(item), False
        entry = {
            "id": "n" + uuid.uuid4().hex[:8],
            "text": text,
            "kind": "missed_call",
            "source": _clean(source, 40) or "phone",
            "when": when_text,
            "created": _now().isoformat(),
            "seen": False,
            "number": number,
            "name": name,
        }
        data["notes"].append(entry)
        if len(data["notes"]) > 500:
            data["notes"] = data["notes"][-500:]
        _save(data)
    return entry, True


def list_notes(kind="", query="", limit=50):
    kind = _clean(kind, 24).lower()
    if kind == "missed":
        kind = "missed_call"
    query = _clean(query, 80).lower()
    try:
        limit = max(1, min(200, int(limit or 50)))
    except (TypeError, ValueError):
        limit = 50
    with _LOCK:
        items = [dict(item) for item in _load()["notes"]]
    items.reverse()
    out = []
    for item in items:
        if kind and item.get("kind") != kind:
            continue
        if query:
            hay = " ".join(str(item.get(k, "")) for k in ("text", "number", "name", "source")).lower()
            if query not in hay:
                continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def missed_calls(unseen_only=False, limit=30):
    items = list_notes(kind="missed_call", limit=limit)
    if unseen_only:
        items = [item for item in items if not item.get("seen")]
    return items


def mark_missed_seen(ids=None):
    wanted = set(str(i) for i in ids) if ids else None
    changed = 0
    with _LOCK:
        data = _load()
        for item in data["notes"]:
            if item.get("kind") != "missed_call" or item.get("seen"):
                continue
            if wanted is None or item.get("id") in wanted:
                item["seen"] = True
                changed += 1
        if changed:
            _save(data)
    return changed


def delete_note(note_id):
    note_id = _clean(note_id, 40)
    if not note_id:
        return False
    with _LOCK:
        data = _load()
        before = len(data["notes"])
        data["notes"] = [item for item in data["notes"] if item.get("id") != note_id]
        if len(data["notes"]) != before:
            _save(data)
            return True
    return False


# --- schedule and meetings ---

def add_event(title, start, end="", location="", notes=""):
    title = _clean(title, 180)
    if not title:
        raise ValueError("The event needs a title.")
    start_dt = _parse_dt(start)
    end_text = ""
    if str(end or "").strip():
        end_dt = _parse_dt(end)
        if end_dt <= start_dt:
            raise ValueError("End time must be after start time.")
        end_text = end_dt.strftime("%Y-%m-%d %H:%M")
    entry = {
        "id": "e" + uuid.uuid4().hex[:8],
        "title": title,
        "start": start_dt.strftime("%Y-%m-%d %H:%M"),
        "end": end_text,
        "location": _clean(location, 120),
        "notes": _clean(notes, 1000),
        "created": _now().isoformat(),
    }
    with _LOCK:
        data = _load()
        data["events"].append(entry)
        if len(data["events"]) > 500:
            data["events"] = data["events"][-500:]
        _save(data)
    return entry


def list_events(day="", limit=50):
    day = _clean(day, 20)
    if day.lower() == "today":
        day = _now().strftime("%Y-%m-%d")
    try:
        limit = max(1, min(200, int(limit or 50)))
    except (TypeError, ValueError):
        limit = 50
    with _LOCK:
        items = [dict(item) for item in _load()["events"]]
    if day:
        items = [item for item in items if str(item.get("start", "")).startswith(day)]
    items.sort(key=lambda item: str(item.get("start", "")))
    return items[:limit]


def today_events():
    return list_events(day=_now().strftime("%Y-%m-%d"))


def delete_event(event_id):
    event_id = _clean(event_id, 40)
    if not event_id:
        return False
    with _LOCK:
        data = _load()
        before = len(data["events"])
        data["events"] = [item for item in data["events"] if item.get("id") != event_id]
        if len(data["events"]) != before:
            _save(data)
            return True
    return False


# --- formatting and tool handlers ---

def note_line(item):
    flag = " [NEW]" if item.get("kind") == "missed_call" and not item.get("seen") else ""
    source = item.get("source") or ""
    when = item.get("when") or ""
    extra = (" - " + source) if source else ""
    return "%s  %s%s: %s%s" % (item.get("id", ""), when, extra, item.get("text", ""), flag)


def event_line(item):
    start = str(item.get("start", ""))
    end = str(item.get("end", ""))
    time_part = start[11:16] if len(start) >= 16 else start
    if end and len(end) >= 16:
        time_part += "-" + end[11:16]
    place = (" @ " + item["location"]) if item.get("location") else ""
    note = (" - " + item["notes"]) if item.get("notes") else ""
    return "%s  %s  %s%s%s" % (item.get("id", ""), start[:10], time_part, " " + item.get("title", ""), place + note)


def describe_notes(items):
    if not items:
        return "No notes found."
    return "Notes (%d):\n- %s" % (len(items), "\n- ".join(note_line(item) for item in items))


def describe_events(items):
    if not items:
        return "No events found."
    return "Schedule (%d):\n- %s" % (len(items), "\n- ".join(event_line(item) for item in items))


def execute_notes(args):
    action = str(args.get("action") or "list").strip().lower()
    if action in ("add", "note", "save"):
        entry = add_note(args.get("text", ""), kind=args.get("kind", "note"), source=args.get("source", "PC"))
        return "Saved note %s: %s" % (entry["id"], entry["text"])
    if action in ("list", "search"):
        query = args.get("query", "") or (args.get("text", "") if action == "search" else "")
        return describe_notes(list_notes(kind=args.get("kind", ""), query=query, limit=args.get("limit", 50)))
    if action in ("missed", "missed_calls", "unseen"):
        items = missed_calls(unseen_only=(action == "unseen") or bool(args.get("unseen", False)),
                             limit=args.get("limit", 30))
        if not items:
            return "No missed calls recorded. On Android, allow Phone permission in Clicker and tap Sync missed calls."
        unseen = sum(1 for item in items if not item.get("seen"))
        return "Missed calls (%d shown, %d new):\n- %s" % (
            len(items), unseen, "\n- ".join(note_line(item) for item in items))
    if action in ("seen", "mark_seen"):
        ids = args.get("ids") if isinstance(args.get("ids"), list) else None
        count = mark_missed_seen(ids)
        return "Marked %d missed call%s as seen." % (count, "" if count == 1 else "s")
    if action in ("delete", "remove"):
        if delete_note(args.get("id", "")):
            return "Deleted note %s." % args.get("id")
        return "No note with that id."
    return "Unknown notes action. Use add, list, search, missed, seen or delete."


def execute_schedule(args):
    action = str(args.get("action") or "list").strip().lower()
    if action in ("add", "event_add", "meeting", "create"):
        entry = add_event(args.get("title", ""), args.get("start", ""), args.get("end", ""),
                          args.get("location", ""), args.get("notes", ""))
        return "Added event %s: %s." % (entry["id"], event_line(entry).split("  ", 1)[-1].strip())
    if action in ("list", "events", "day"):
        day = args.get("day", "")
        return describe_events(list_events(day=day, limit=args.get("limit", 50)))
    if action in ("today", "now"):
        return describe_events(today_events())
    if action in ("delete", "remove"):
        if delete_event(args.get("id", "")):
            return "Deleted event %s." % args.get("id")
        return "No event with that id."
    return "Unknown schedule action. Use add, list, today or delete."
