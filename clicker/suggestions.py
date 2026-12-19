"""Proactive suggestions like HeyClicky: things Clicker can take off your plate right now."""

import hashlib
import json
import os
import threading
from datetime import datetime, timedelta

from . import memory, notebook
from .config import data_dir

_LOCK = threading.RLock()
_LAST = []


def suggestions_path():
    override = (os.environ.get("CLICKER_SUGGESTIONS") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "suggestions.json")


def _load():
    try:
        with open(suggestions_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            data.setdefault("dismissed", [])
            data.setdefault("accepted", [])
            return data
    except (OSError, ValueError):
        pass
    return {"dismissed": [], "accepted": []}


def _save(data):
    path = suggestions_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _sid(kind, title):
    return "s" + hashlib.sha1((kind + "|" + title).encode("utf-8")).hexdigest()[:7]


def _item(kind, title, description, prompt, minutes=5):
    return {"id": _sid(kind, title), "kind": kind, "title": title, "description": description,
            "prompt": prompt, "minutes": minutes}


def generate(store=None, cfg=None, now=None, use_cache=False):
    """Build suggestions from today's schedule, reminders, missed calls and notes."""
    global _LAST
    now = now or datetime.now()
    store = store or memory.get_store()
    items = []
    try:
        events = notebook.today_events()
    except Exception:
        events = []
    for event in events:
        start = str(event.get("start", ""))
        try:
            when = datetime.fromisoformat(start)
            if when + timedelta(minutes=30) < now:
                continue
        except (TypeError, ValueError):
            pass
        title = "Get ready for %s" % event.get("title", "meeting")
        desc = "Today at %s%s" % (start[11:16] if len(start) >= 16 else start,
                                  (" at " + event["location"]) if event.get("location") else "")
        prompt = ("Help me get ready for my event '%s' at %s%s. List what I need to prepare and one short checklist."
                  % (event.get("title", ""), start, (" at " + event["location"]) if event.get("location") else ""))
        items.append(_item("event", title, desc, prompt, 5))
    try:
        reminders = store.list_reminders()
    except Exception:
        reminders = []
    for reminder in reminders[:5]:
        if reminder.get("kind") == "timer":
            continue
        due = str(reminder.get("due", ""))
        title = "Handle: %s" % str(reminder.get("text", "reminder"))[:70]
        desc = "Due %s" % due.replace("T", " ")[:16]
        prompt = "Help me handle this reminder: %s (due %s). Give me the next steps." % (
            reminder.get("text", ""), due.replace("T", " ")[:16])
        items.append(_item("reminder", title, desc, prompt, 10))
    try:
        missed = notebook.missed_calls(unseen_only=True, limit=5)
    except Exception:
        missed = []
    if missed:
        names = ", ".join(str(m.get("name") or m.get("number") or "unknown") for m in missed[:4])
        items.append(_item("missed_call", "Review missed calls",
                           "%d new missed call%s: %s" % (len(missed), "" if len(missed) == 1 else "s", names),
                           "Review my new missed calls (%s) and tell me what I should do." % names, 3))
    try:
        notes = notebook.list_notes(limit=3)
    except Exception:
        notes = []
    if notes:
        items.append(_item("notes", "Review my recent notes",
                           "You have %d recent note%s." % (len(notes), "" if len(notes) == 1 else "s"),
                           "Review my recent notes and tell me what needs action today.", 4))
    items.append(_item("day", "Plan my day",
                       "A short plan from your schedule, reminders and notes.",
                       "Give me a short, clear plan for today using my schedule, reminders, notes and new missed calls. "
                       "Put the most important thing first.", 5))
    items.append(_item("briefing", "Daily briefing",
                       "Weather, PC status, plans, smart home and workflows.",
                       "Give me my daily briefing. Ask for my city only if you need it for weather.", 5))
    data = _load()
    dismissed = set(data.get("dismissed") or [])
    accepted = set(data.get("accepted") or [])
    adjusted = data.get("adjusted") or {}
    seen = set()
    out = []
    for item in items:
        if item["id"] in dismissed or item["id"] in seen:
            continue
        seen.add(item["id"])
        change = str(adjusted.get(item["id"]) or "").strip()
        if change:
            item["prompt"] = item["prompt"] + " Change: " + change[:300]
            item["description"] = change[:160]
            item["adjusted"] = True
        item["accepted"] = item["id"] in accepted
        out.append(item)
        if len(out) >= 6:
            break
    _LAST = out
    if not use_cache:
        data["last_generated"] = now.replace(microsecond=0).isoformat()
        _save(data)
    return out


def _find(sid):
    global _LAST
    if not _LAST:
        generate(use_cache=True)
    for item in _LAST:
        if item.get("id") == sid:
            return item
    return None


def accept(sid, cfg=None, hooks=None):
    item = _find(str(sid or "").strip())
    if not item:
        generate()
        item = _find(str(sid or "").strip())
    if not item:
        return None, "No suggestion has that id. Ask for suggestions first."
    data = _load()
    if item["id"] not in (data.get("accepted") or []):
        data.setdefault("accepted", []).append(item["id"])
        _save(data)
    hook_app = getattr(hooks, "app", None) if hooks is not None else None
    if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "start_task"):
        hook_app.post(lambda p=item["prompt"]: hook_app.start_task(p))
        return item, "Started suggestion: %s. Doing it now." % item["title"]
    return item, "Suggestion '%s' is ready.\nPrompt: %s" % (item["title"], item["prompt"])


def dismiss(sid):
    item = _find(str(sid or "").strip())
    if not item:
        generate()
        item = _find(str(sid or "").strip())
    if not item:
        return None
    data = _load()
    if item["id"] not in data.setdefault("dismissed", []):
        data["dismissed"].append(item["id"])
        _save(data)
    return item


def adjust(sid, change):
    item = _find(str(sid or "").strip())
    if not item:
        generate()
        item = _find(str(sid or "").strip())
    if not item:
        return None
    change = " ".join(str(change or "").split())
    if change:
        data = _load()
        data.setdefault("adjusted", {})[item["id"]] = change[:300]
        _save(data)
        item["prompt"] = item["prompt"] + " Change: " + change[:300]
        item["description"] = change[:160]
        item["adjusted"] = True
    return item


def format_suggestions(items=None, limit=5):
    items = generate(use_cache=True) if items is None else items
    items = [item for item in items if not item.get("accepted")]
    if not items:
        return "No suggestions right now. All done, or dismissed. Say suggestions again later."
    lines = ["Suggestions (say do <id>, adjust <id> <change>, or nah <id>):"]
    for item in items[:limit]:
        lines.append("- %s [%s] %s (%d min): %s" % (
            item["title"], item["id"], item["description"], item.get("minutes", 5), item.get("prompt", "")[:180]))
    return "\n".join(lines)


def execute_suggestions(args, cfg=None, hooks=None):
    action = str(args.get("action") or "list").strip().lower()
    if action in ("list", "show", "suggest", "morning"):
        return format_suggestions(generate(cfg=cfg), limit=args.get("limit", 5))
    if action in ("do", "accept", "run", "start"):
        item, message = accept(args.get("id", ""), cfg=cfg, hooks=hooks)
        return message
    if action in ("dismiss", "nah", "no", "skip"):
        item = dismiss(args.get("id", ""))
        return ("Dismissed suggestion: %s" % item["title"]) if item else "No suggestion has that id."
    if action in ("adjust", "change", "edit"):
        item = adjust(args.get("id", ""), args.get("change", "") or args.get("text", ""))
        return ("Adjusted suggestion '%s': %s\nNew prompt: %s" % (item["title"], item.get("description", ""), item["prompt"])) if item else "No suggestion has that id."
    if action in ("reset", "clear"):
        data = _load()
        data["dismissed"] = []
        data["accepted"] = []
        data["adjusted"] = {}
        _save(data)
        return "Reset all dismissed, accepted and adjusted suggestions."
    return "Unknown suggestions action. Use list, do, dismiss, adjust or reset."
