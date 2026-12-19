"""Parallel-style workflows for Clicker: several jobs that share one Clicker worker.

Workflows are saved in %APPDATA%\\Clicker\\workflows.json (or CLICKER_WORKFLOWS).
Each active workflow gets a turn, round by round, so you can keep several jobs
going from the PC or the phone: fix a repo, polish a game, write docs, and more.
They still use Clicker's normal tools, safety checks and provider limits.
"""

import json
import os
import threading
import uuid
from datetime import datetime

_LOCK = threading.RLock()

DONE_MARK = "[WORKFLOW_DONE]"
BLOCKED_MARK = "[WORKFLOW_BLOCKED]"

DOT_COLORS = ("#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#fb7185", "#60a5fa")

STATUS_LABELS = {
    "active": "active",
    "paused": "paused",
    "done": "done",
    "blocked": "needs you",
    "stopped": "stopped",
}


def workflows_path():
    override = os.environ.get("CLICKER_WORKFLOWS")
    if override:
        return override
    folder = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Clicker")
    return os.path.join(folder, "workflows.json")


def _now():
    return datetime.now().replace(microsecond=0).isoformat()


def _clean(text, limit):
    return " ".join(str(text or "").split())[:limit]


def _color_for(seed, preferred=""):
    preferred = str(preferred or "").strip().lower()
    if preferred.startswith("#") and len(preferred) in (4, 7):
        return preferred
    total = sum(ord(ch) for ch in str(seed or "workflow"))
    return DOT_COLORS[total % len(DOT_COLORS)]


def _normalize(item):
    out = dict(item)
    out["id"] = str(out.get("id") or "")
    out["name"] = _clean(out.get("name") or out.get("goal") or "Workflow", 60) or "Workflow"
    out["goal"] = _clean(out.get("goal") or out.get("name") or "", 1200)
    out["repo"] = _clean(out.get("repo") or "", 180)
    out["folder"] = _clean(out.get("folder") or "", 400)
    out["color"] = _color_for(out["id"] or out["name"], out.get("color") or "")
    out["status"] = str(out.get("status") or "active").strip().lower()
    if out["status"] not in STATUS_LABELS:
        out["status"] = "paused"
    try:
        out["round"] = max(0, int(out.get("round", 0) or 0))
    except (TypeError, ValueError):
        out["round"] = 0
    try:
        out["errors"] = max(0, int(out.get("errors", 0) or 0))
    except (TypeError, ValueError):
        out["errors"] = 0
    out["last_result"] = str(out.get("last_result") or "")[:2000]
    out["created"] = str(out.get("created") or _now())
    out["updated"] = str(out.get("updated") or out["created"])
    return out


def _load():
    path = workflows_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    items = data.get("workflows", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    out = []
    for item in items:
        if isinstance(item, dict) and item.get("id"):
            out.append(_normalize(item))
    return out


def _save(items):
    path = workflows_path()
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "workflows": items[-60:]}, f, indent=2)
    os.replace(tmp, path)


def create(goal, name="", repo="", folder="", color=""):
    """Make a new active workflow and save it."""
    goal = _clean(goal, 1200)
    if not goal:
        raise ValueError("Tell Clicker what the workflow should do first.")
    with _LOCK:
        items = _load()
        wid = "w" + uuid.uuid4().hex[:7]
        entry = _normalize({
            "id": wid,
            "name": _clean(name, 60) or goal[:48],
            "goal": goal,
            "repo": _clean(repo, 180),
            "folder": _clean(folder, 400),
            "color": _color_for(wid, color),
            "status": "active",
            "round": 0,
            "errors": 0,
            "created": _now(),
            "updated": _now(),
            "last_result": "",
        })
        items.append(entry)
        _save(items)
        return entry


def get(wid):
    wid = str(wid or "").strip()
    if not wid:
        return None
    with _LOCK:
        for item in _load():
            if item.get("id") == wid:
                return item
    return None


def list_workflows():
    with _LOCK:
        return _load()


def active_workflows():
    return [item for item in list_workflows() if item.get("status") == "active"]


def update(wid, **fields):
    wid = str(wid or "").strip()
    if not wid:
        return None
    with _LOCK:
        items = _load()
        for index, item in enumerate(items):
            if item.get("id") == wid:
                merged = dict(item)
                merged.update(fields)
                items[index] = _normalize(merged)
                items[index]["updated"] = _now()
                _save(items)
                return dict(items[index])
    return None


def mark_round(wid):
    entry = get(wid)
    if not entry:
        return None
    return update(wid, round=entry.get("round", 0) + 1)


def set_status(wid, status, result=""):
    fields = {"status": status}
    if result:
        fields["last_result"] = str(result)[:2000]
    return update(wid, **fields)


def delete(wid):
    wid = str(wid or "").strip()
    if not wid:
        return False
    with _LOCK:
        items = _load()
        kept = [item for item in items if item.get("id") != wid]
        if len(kept) == len(items):
            return False
        _save(kept)
        return True


def next_prompt(entry):
    """Round prompt for one workflow. Markers tell the app when to stop."""
    goal = entry.get("goal", "")
    name = entry.get("name") or "Workflow"
    result = str(entry.get("last_result") or "").strip()
    round_no = int(entry.get("round", 0) or 0)
    context = ""
    if entry.get("folder"):
        context += "Local project folder for this workflow: %s\n" % entry["folder"]
    if entry.get("repo"):
        context += "GitHub repo for this workflow: %s\n" % entry["repo"]
    return (
        "You are running workflow \"%s\" as part of Clicker's multiple workflows.\n"
        "Workflow goal: %s\n"
        "%s"
        "Round: %d\nWhat happened last round: %s\n\n"
        "Keep going until this workflow's whole goal is done. You have all of Clicker's tools, including "
        "github_repo for GitHub work, files and project tools. Work only on this workflow's project or repo "
        "when one is given; do not undo other projects' work. Other workflows may run in the turns between "
        "your rounds, so check the current state of files before editing.\n"
        "If one step is done, choose the next step and continue in this same round.\n"
        "When the whole goal is finished, say in one or two short lines what you did, then write %s at the very end.\n"
        "If a real login, password, permission, payment or missing fact from the user stops you, explain in one short "
        "line what the user must do, then write %s at the very end."
        % (name, goal, context, max(1, round_no),
           result[-1200:] if result else "Nothing yet; this is the first round.", DONE_MARK, BLOCKED_MARK)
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
            mark = DONE_MARK if status == "done" else BLOCKED_MARK
            text = text[:cut] + text[cut + len(mark):]
    text = text.replace(DONE_MARK, "").replace(BLOCKED_MARK, "")
    lines = [line.rstrip() for line in text.strip().splitlines()]
    cleaned = "\n".join(line for line in lines if line.strip()).strip()
    return status, cleaned or ("Workflow finished." if status == "done" else
                               ("Workflow needs you." if status == "blocked" else ""))


def describe_workflows(items=None):
    items = list_workflows() if items is None else items
    if not items:
        return "No workflows yet. Start one with workflow action start, goal, and optional name, repo or folder."
    lines = ["Workflows:"]
    for item in items[-20:]:
        extra = []
        if item.get("repo"):
            extra.append("repo " + item["repo"])
        if item.get("folder"):
            extra.append("folder " + item["folder"])
        label = STATUS_LABELS.get(item.get("status"), item.get("status") or "unknown")
        line = "- %s: %s [%s] round %d" % (item.get("name"), item.get("goal", "")[:110], label,
                                           int(item.get("round", 0) or 0))
        if extra:
            line += " (" + "; ".join(extra) + ")"
        if item.get("last_result"):
            line += " | last: " + " ".join(str(item["last_result"]).split())[:120]
        lines.append(line)
    return "\n".join(lines)
