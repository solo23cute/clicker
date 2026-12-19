"""Long-term memory: facts, reminders, scheduled tasks and recent activity."""

import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, time as dt_time


def memory_path():
    override = os.environ.get("CLICKER_MEMORY")
    if override:
        return override
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Clicker", "memory.json")


_UNIT_DELTA = {
    "second": timedelta(seconds=1),
    "minute": timedelta(minutes=1),
    "hour": timedelta(hours=1),
    "day": timedelta(days=1),
}


def parse_due(text):
    """Parse a local date and time. Raise ValueError with a friendly message."""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("I need a date and time, like 2026-12-19 15:00.")
    cleaned = raw.replace("Z", "").strip()
    try:
        value = datetime.fromisoformat(cleaned)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%d-%m-%Y %H:%M", "%Y-%m-%d"):
            try:
                value = datetime.strptime(cleaned, fmt)
                break
            except ValueError:
                value = None
        if value is None:
            raise ValueError("I could not read the time '%s'. Use a form like 2026-12-19 15:00." % raw)
    return value.replace(microsecond=0)


def parse_repeat(repeat):
    rep = str(repeat or "none").strip().lower()
    if rep in ("", "none", "once", "no", "never"):
        return "none"
    if rep in ("daily", "every day", "everyday"):
        return "daily"
    if rep in ("weekdays", "every weekday"):
        return "weekdays"
    if rep in ("weekly", "every week"):
        return "weekly"
    if rep in ("hourly", "every hour"):
        return "hourly"
    match = re.fullmatch(r"every\s+(\d+)\s*(second|minute|hour|day)s?", rep)
    if match:
        count = int(match.group(1))
        unit = match.group(2)
        if count <= 0:
            raise ValueError("The repeat count must be 1 or more.")
        return "every %d %s%s" % (count, unit, "" if count == 1 else "s")
    raise ValueError(
        "I do not know the repeat '%s'. Use none, daily, weekdays, weekly, hourly, "
        "or something like 'every 30 minutes'." % repeat
    )


def next_scheduled_due(time_text, repeat="daily", date_text="", now=None):
    """Compute the next local run time for a daily or repeating task.

    time_text is a time of day like 09:00 or 9:30 pm. date_text is an optional
    YYYY-MM-DD start date. repeat is once/none, daily, weekdays or weekly.
    """
    now = now or datetime.now()
    raw = str(time_text or "").strip().lower()
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", raw)
    if not match:
        raise ValueError("Give a time like 09:00 or 21:30.")
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    ampm = match.group(3)
    if ampm:
        hour = hour % 12 + (12 if ampm == "pm" else 0)
    if hour > 23 or minute > 59:
        raise ValueError("That time is not valid. Use 00:00 to 23:59.")
    rep = parse_repeat(repeat)
    if rep not in ("none", "daily", "weekdays", "weekly"):
        raise ValueError("Use once, daily, weekdays or weekly for a scheduled task.")
    date_text = str(date_text or "").strip()
    if date_text:
        try:
            day = datetime.strptime(date_text[:10], "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("I could not read the date '%s'. Use YYYY-MM-DD." % date_text)
    else:
        day = now.date()
    due = datetime.combine(day, dt_time(hour, minute)).replace(second=0, microsecond=0)
    if rep == "daily":
        while due <= now:
            due += timedelta(days=1)
    elif rep == "weekdays":
        if due <= now:
            due += timedelta(days=1)
        while due.weekday() >= 5:
            due += timedelta(days=1)
    elif rep == "weekly":
        if due <= now:
            due += timedelta(weeks=1)
    else:
        if due <= now:
            if date_text:
                raise ValueError("That date and time is already past.")
            due += timedelta(days=1)
    return due.replace(microsecond=0)


def next_due(due, repeat):
    """Return the next datetime for a repeat rule, or None for a one-time item."""
    rep = str(repeat or "none").strip().lower()
    if rep in ("", "none"):
        return None
    if rep == "daily":
        return due + timedelta(days=1)
    if rep == "weekdays":
        nxt = due + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return nxt
    if rep == "weekly":
        return due + timedelta(weeks=1)
    if rep == "hourly":
        return due + timedelta(hours=1)
    match = re.fullmatch(r"every\s+(\d+)\s*(second|minute|hour|day)s?", rep)
    if match:
        count = int(match.group(1))
        return due + _UNIT_DELTA[match.group(2)] * count
    return due + timedelta(days=1)


class MemoryStore:
    """Stored in %APPDATA%\\Clicker\\memory.json."""

    def __init__(self, path=None):
        self.path = path or memory_path()
        self.lock = threading.RLock()
        self.data = {"facts": [], "reminders": [], "history": [], "skills": [], "profile": {}}
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for key in ("facts", "reminders", "history", "skills"):
                    if isinstance(saved.get(key), list):
                        self.data[key] = saved[key]
                if isinstance(saved.get("profile"), dict):
                    self.data["profile"] = saved["profile"]
        except (OSError, ValueError):
            pass

    def _save(self):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.data))

    # --- facts ---
    def add_fact(self, text):
        text = str(text or "").strip()
        if not text:
            raise ValueError("The fact is empty.")
        with self.lock:
            for item in self.data["facts"]:
                if item.get("text", "").lower() == text.lower():
                    return item
            item = {"text": text, "added": datetime.now().replace(microsecond=0).isoformat()}
            self.data["facts"].append(item)
            self._save()
            return item

    def list_facts(self, query=""):
        query = str(query or "").strip().lower()
        with self.lock:
            facts = [item.get("text", "") for item in self.data["facts"]]
        if query:
            words = [w for w in re.split(r"\W+", query) if w]
            matched = [f for f in facts if any(w in f.lower() for w in words)]
            if matched:
                return matched
        return facts

    def forget_fact(self, text):
        target = str(text or "").strip().lower()
        with self.lock:
            for index, item in enumerate(self.data["facts"]):
                if item.get("text", "").lower() == target or target in item.get("text", "").lower():
                    removed = self.data["facts"].pop(index)
                    self._save()
                    return removed.get("text", "")
        return None

    def forget_fact_at(self, index):
        with self.lock:
            if 0 <= index < len(self.data["facts"]):
                removed = self.data["facts"].pop(index)
                self._save()
                return removed.get("text", "")
        return None

    # --- skills ---
    def add_skill(self, name, steps):
        name = str(name or "").strip()
        steps = str(steps or "").strip()
        if not name:
            raise ValueError("The skill needs a name.")
        if not steps:
            raise ValueError("The skill needs steps to follow.")
        now = datetime.now().replace(microsecond=0).isoformat()
        with self.lock:
            for item in self.data["skills"]:
                if item.get("name", "").lower() == name.lower():
                    item["steps"] = steps
                    item["added"] = now
                    self._save()
                    return item
            item = {"name": name, "steps": steps, "added": now}
            self.data["skills"].append(item)
            self._save()
            return item

    def list_skills(self):
        with self.lock:
            return [dict(item) for item in self.data["skills"]]

    def get_skill(self, name):
        target = str(name or "").strip().lower()
        with self.lock:
            for item in self.data["skills"]:
                if item.get("name", "").lower() == target or target in item.get("name", "").lower():
                    return dict(item)
        return None

    def delete_skill(self, name):
        target = str(name or "").strip().lower()
        with self.lock:
            for index, item in enumerate(self.data["skills"]):
                if item.get("name", "").lower() == target or target in item.get("name", "").lower():
                    removed = self.data["skills"].pop(index)
                    self._save()
                    return removed.get("name", "")
        return None

    # --- reminders and routines ---
    def add_reminder(self, text, due, repeat="none", kind="reminder", prompt=""):
        text = str(text or "").strip()
        if not text:
            raise ValueError("The reminder text is empty.")
        due_dt = parse_due(due)
        repeat_norm = parse_repeat(repeat)
        with self.lock:
            entry = {
                "id": uuid.uuid4().hex[:8],
                "kind": kind if kind in ("routine", "timer") else "reminder",
                "text": text,
                "prompt": str(prompt or text).strip(),
                "due": due_dt.isoformat(),
                "repeat": repeat_norm,
                "done": False,
                "created": datetime.now().replace(microsecond=0).isoformat(),
                "last_result": "",
                "last_run": "",
                "runs": 0,
            }
            self.data["reminders"].append(entry)
            self._save()
            return entry

    def list_reminders(self, include_done=False):
        with self.lock:
            items = [dict(r) for r in self.data["reminders"] if include_done or not r.get("done")]
        items.sort(key=lambda r: r.get("due", ""))
        return items

    def get_reminder(self, rid):
        rid = str(rid or "").strip()
        with self.lock:
            for item in self.data["reminders"]:
                if item.get("id") == rid:
                    return dict(item)
        return None

    def record_reminder_result(self, rid, text, when=None):
        """Save the latest result of a scheduled task so it can be read later."""
        rid = str(rid or "").strip()
        text = str(text or "").strip()[:4000]
        stamp = (when or datetime.now()).replace(microsecond=0).isoformat()
        with self.lock:
            for item in self.data["reminders"]:
                if item.get("id") == rid:
                    item["last_result"] = text
                    item["last_run"] = stamp
                    item["runs"] = int(item.get("runs", 0) or 0) + 1
                    self._save()
                    return True
        return False

    def complete_reminder(self, rid):
        with self.lock:
            for item in self.data["reminders"]:
                if item.get("id") == rid:
                    item["done"] = True
                    self._save()
                    return item.get("text", "")
        return None

    def delete_reminder(self, rid):
        with self.lock:
            for index, item in enumerate(self.data["reminders"]):
                if item.get("id") == rid:
                    removed = self.data["reminders"].pop(index)
                    self._save()
                    return removed.get("text", "")
        return None

    def due_reminders(self, now=None):
        """Return items that are due and move them forward or mark them done."""
        now = now or datetime.now()
        fired = []
        with self.lock:
            changed = False
            for item in self.data["reminders"]:
                if item.get("done"):
                    continue
                try:
                    due = datetime.fromisoformat(item.get("due", ""))
                except ValueError:
                    continue
                if due > now:
                    continue
                fired.append(dict(item))
                nxt = next_due(due, item.get("repeat", "none"))
                guard = 0
                while nxt is not None and nxt <= now and guard < 10000:
                    nxt = next_due(nxt, item.get("repeat", "none"))
                    guard += 1
                if nxt is None:
                    item["done"] = True
                else:
                    item["due"] = nxt.replace(microsecond=0).isoformat()
                changed = True
            if changed:
                self._save()
        return fired

    # --- profile ---
    def profile(self):
        """Copy of the saved profile (name, plans and other profile fields)."""
        with self.lock:
            data = self.data.get("profile")
            return dict(data) if isinstance(data, dict) else {}

    def set_profile(self, **fields):
        """Save profile fields such as name or plans."""
        with self.lock:
            data = self.data.get("profile")
            if not isinstance(data, dict):
                data = {}
                self.data["profile"] = data
            data.update(fields)
            self._save()
            return dict(data)

    # --- relationship ---
    def bump_talks(self):
        """Count one more chat with the user. More talks make Clicker friendlier."""
        with self.lock:
            profile = self.data.setdefault("profile", {})
            profile["talks"] = self.talks() + 1
            profile["last_seen"] = datetime.now().replace(microsecond=0).isoformat()
            self._save()
            return profile["talks"]

    def talks(self):
        with self.lock:
            raw = (self.data.get("profile") or {}).get("talks", 0)
            try:
                return max(0, int(raw or 0))
            except (TypeError, ValueError):
                return 0

    # --- history ---
    def add_history(self, question, answer, kind="ask"):
        with self.lock:
            self.data["history"].append({
                "time": datetime.now().replace(microsecond=0).isoformat(),
                "question": str(question or "")[:600],
                "answer": str(answer or "")[:1200],
                "kind": kind,
            })
            self.data["history"] = self.data["history"][-60:]
            self._save()


_STORE = None


def get_store():
    global _STORE
    if _STORE is None:
        _STORE = MemoryStore()
    return _STORE


def reset_store():
    """Forget the shared store. Used by tests."""
    global _STORE
    _STORE = None
