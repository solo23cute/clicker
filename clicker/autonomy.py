"""Self-running missions for Clicker: long goals that keep working round by round.

Missions are saved in %APPDATA%\\Clicker\\missions.json (or CLICKER_MISSIONS).
The app resumes an active mission after a restart. Clicker still uses its normal
tools, safety checks and provider limits; it stops when the goal is done, when the
user stops or pauses it, or when it is truly blocked.
"""

import json
import os
import threading
import uuid
from datetime import datetime

_LOCK = threading.RLock()

DONE_MARK = "[MISSION_DONE]"
BLOCKED_MARK = "[MISSION_BLOCKED]"


def missions_path():
    override = os.environ.get("CLICKER_MISSIONS")
    if override:
        return override
    folder = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Clicker")
    return os.path.join(folder, "missions.json")


def _now():
    return datetime.now().replace(microsecond=0).isoformat()


def _load():
    path = missions_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    items = data.get("missions", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return [dict(item) for item in items if isinstance(item, dict) and item.get("id")]


def _save(items):
    path = missions_path()
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "missions": items[-50:]}, f, indent=2)
    os.replace(tmp, path)


def create(goal):
    """Make a new active mission and save it."""
    goal = " ".join(str(goal or "").split())
    if not goal:
        raise ValueError("Give the mission a goal first.")
    with _LOCK:
        items = _load()
        entry = {
            "id": "m" + uuid.uuid4().hex[:7],
            "goal": goal[:600],
            "status": "active",
            "round": 0,
            "created": _now(),
            "updated": _now(),
            "last_result": "",
            "errors": 0,
        }
        items.append(entry)
        _save(items)
        return entry


def get(mid):
    mid = str(mid or "").strip()
    if not mid:
        return None
    with _LOCK:
        for item in _load():
            if item.get("id") == mid:
                return item
    return None


def list_missions(include_all=True):
    with _LOCK:
        items = _load()
    if include_all:
        return items
    return [item for item in items if item.get("status") in ("active", "paused")]


def active_mission():
    """Return the newest active mission, or None."""
    with _LOCK:
        for item in reversed(_load()):
            if item.get("status") == "active":
                return item
    return None


def update(mid, **fields):
    mid = str(mid or "").strip()
    if not mid:
        return None
    with _LOCK:
        items = _load()
        for item in items:
            if item.get("id") == mid:
                item.update(fields)
                item["updated"] = _now()
                _save(items)
                return dict(item)
    return None


def mark_round(mid):
    """Count one more work round and return the mission."""
    entry = get(mid)
    if not entry:
        return None
    return update(mid, round=int(entry.get("round", 0) or 0) + 1)


def set_status(mid, status, result=""):
    fields = {"status": status}
    if result:
        fields["last_result"] = str(result)[:2000]
    return update(mid, **fields)


def next_prompt(entry):
    """Round prompt for the agent. Markers tell the app when to stop."""
    goal = entry.get("goal", "")
    result = str(entry.get("last_result") or "").strip()
    round_no = int(entry.get("round", 0) or 0)
    return (
        "You are running your own mission by yourself, with all of Clicker's tools.\n"
        "Mission goal: %s\nRound: %d\nWhat happened last round: %s\n\n"
        "Keep going until the whole goal is done. Look at the screen, use tools, make sensible choices, "
        "and do not ask the user questions unless you are truly blocked.\n"
        "If one step is done, choose the next step and continue in this same round.\n"
        "When the whole goal is finished, say in one or two short lines what you did, then write %s at the very end.\n"
        "If a real login, password, permission, payment or missing fact from the user stops you, explain in one short "
        "line what the user must do, then write %s at the very end."
        % (goal, max(1, round_no), result[-1200:] if result else "Nothing yet; this is the first round.", DONE_MARK, BLOCKED_MARK)
    )


def parse_result(raw):
    """Return ('done', clean_text), ('blocked', clean_text) or ('continue', clean_text)."""
    text = str(raw or "")
    upper = text.upper()
    done_at = upper.rfind(DONE_MARK)
    blocked_at = upper.rfind(BLOCKED_MARK)
    status = "continue"
    cut = None
    if done_at >= 0 or blocked_at >= 0:
        if done_at > blocked_at:
            status = "done"
            cut = done_at
        elif blocked_at >= 0:
            status = "blocked"
            cut = blocked_at
        if cut is not None:
            tail = text[cut + len(DONE_MARK if status == "done" else BLOCKED_MARK):]
            text = text[:cut] + tail
    text = text.replace(DONE_MARK, "").replace(BLOCKED_MARK, "")
    lines = [line.rstrip() for line in text.strip().splitlines()]
    cleaned = "\n".join(line for line in lines if line.strip()).strip()
    return status, cleaned or ("Mission finished." if status == "done" else ("Mission blocked." if status == "blocked" else ""))
