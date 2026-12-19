"""Named Jarvis agents (like HeyClicky Clickys) with their own instructions, memory, history and folder."""

import json
import os
import re
import threading
import uuid
from datetime import datetime

from .config import data_dir, output_dir

_LOCK = threading.RLock()


def agents_path():
    override = (os.environ.get("CLICKER_AGENTS") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "agents.json")


def agents_root(cfg=None):
    override = (os.environ.get("CLICKER_AGENTS_DIR") or "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(output_dir("projects", cfg or {}), "Agents")


def _now():
    return datetime.now().replace(microsecond=0).isoformat()


def _slug(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return slug[:50] or "agent"


def _load():
    try:
        with open(agents_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("agents"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"agents": []}


def _save(data):
    path = agents_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _find(data, query):
    target = str(query or "").strip().lower()
    if not target:
        return None
    for agent in data["agents"]:
        if agent.get("id", "").lower() == target or agent.get("name", "").lower() == target:
            return agent
    for agent in data["agents"]:
        if target in agent.get("name", "").lower():
            return agent
    return None


def _write_readme(agent):
    try:
        os.makedirs(agent["folder"], exist_ok=True)
        path = os.path.join(agent["folder"], "README.md")
        text = ("# %s\n\nRole: %s\n\n## Instructions\n%s\n\nCreated: %s\n\n"
                "This folder belongs to the Clicker agent %s. Notes and files from this agent stay here.\n"
                % (agent["name"], agent.get("role") or "Assistant", agent.get("instructions") or "Be helpful and honest.",
                   agent.get("created", ""), agent["name"]))
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


def create_agent(name, instructions="", role="", color="", cfg=None):
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise ValueError("Give the agent a name first.")
    with _LOCK:
        data = _load()
        if any(a.get("name", "").lower() == name.lower() for a in data["agents"]):
            raise ValueError("An agent named '%s' already exists." % name)
        agent_id = "a" + uuid.uuid4().hex[:7]
        folder = os.path.join(agents_root(cfg), "%s_%s" % (_slug(name), agent_id))
        os.makedirs(folder, exist_ok=True)
        agent = {
            "id": agent_id,
            "name": name,
            "role": " ".join(str(role or "").split())[:120],
            "color": str(color or "").strip()[:24],
            "instructions": " ".join(str(instructions or "").split())[:2000],
            "folder": folder,
            "created": _now(),
            "updated": _now(),
            "memory": [],
            "history": [],
        }
        data["agents"].append(agent)
        if len(data["agents"]) > 100:
            data["agents"] = data["agents"][-100:]
        _save(data)
        _write_readme(agent)
        return dict(agent)


def list_agents():
    with _LOCK:
        return [dict(agent) for agent in _load()["agents"]]


def get_agent(query):
    with _LOCK:
        agent = _find(_load(), query)
        return dict(agent) if agent else None


def update_agent(query, name="", instructions="", role="", color=""):
    with _LOCK:
        data = _load()
        agent = _find(data, query)
        if not agent:
            return None
        if name:
            new_name = " ".join(str(name).split())[:80]
            if any(a is not agent and a.get("name", "").lower() == new_name.lower() for a in data["agents"]):
                raise ValueError("An agent named '%s' already exists." % new_name)
            agent["name"] = new_name
        if instructions:
            agent["instructions"] = " ".join(str(instructions).split())[:2000]
        if role:
            agent["role"] = " ".join(str(role).split())[:120]
        if color:
            agent["color"] = str(color).strip()[:24]
        agent["updated"] = _now()
        _save(data)
        _write_readme(agent)
        return dict(agent)


def delete_agent(query):
    with _LOCK:
        data = _load()
        agent = _find(data, query)
        if not agent:
            return None
        data["agents"] = [a for a in data["agents"] if a is not agent]
        _save(data)
        return dict(agent)


def remember(query, text):
    text = " ".join(str(text or "").split())
    if not text:
        raise ValueError("The agent memory text is empty.")
    with _LOCK:
        data = _load()
        agent = _find(data, query)
        if not agent:
            raise ValueError("No agent found with that name.")
        item = {"text": text[:2000], "added": _now()}
        agent.setdefault("memory", []).append(item)
        agent["memory"] = agent["memory"][-200:]
        agent["updated"] = _now()
        _save(data)
        try:
            os.makedirs(agent["folder"], exist_ok=True)
            with open(os.path.join(agent["folder"], "notes.md"), "a", encoding="utf-8") as f:
                f.write("- %s (%s)\n" % (text, item["added"]))
        except OSError:
            pass
        return dict(agent), item


def recall(query, text=""):
    agent = get_agent(query)
    if not agent:
        return None, []
    words = [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if len(w) > 1]
    items = agent.get("memory") or []
    if words:
        matched = [item for item in items if any(w in item.get("text", "").lower() for w in words)]
        if matched:
            return agent, matched
    return agent, items


def log_history(query, question, answer):
    with _LOCK:
        data = _load()
        agent = _find(data, query)
        if not agent:
            return None
        agent.setdefault("history", []).append({
            "time": _now(), "question": str(question or "")[:600], "answer": str(answer or "")[:1200],
        })
        agent["history"] = agent["history"][-50:]
        agent["updated"] = _now()
        _save(data)
        return dict(agent)


def write_note(query, filename, content):
    agent = get_agent(query)
    if not agent:
        raise ValueError("No agent found with that name.")
    filename = os.path.basename(str(filename or "note.md").strip()) or "note.md"
    filename = re.sub(r"[^A-Za-z0-9._ -]+", "_", filename)[:80]
    if not os.path.isdir(agent["folder"]):
        os.makedirs(agent["folder"], exist_ok=True)
    path = os.path.join(agent["folder"], filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(content or ""))
    return path


def describe_agent(agent, full=False):
    lines = ["Agent %s [%s]" % (agent.get("name", ""), agent.get("id", ""))]
    if agent.get("role"):
        lines.append("Role: %s" % agent["role"])
    if agent.get("instructions"):
        lines.append("Instructions: %s" % agent["instructions"])
    lines.append("Folder: %s" % agent.get("folder", ""))
    memory = agent.get("memory") or []
    if memory:
        lines.append("Memory (%d): %s" % (len(memory), "; ".join(item.get("text", "") for item in memory[-8:])))
    if full:
        history = agent.get("history") or []
        if history:
            lines.append("Recent history (%d):" % len(history))
            for item in history[-5:]:
                lines.append("- Q: %s | A: %s" % (item.get("question", "")[:120], item.get("answer", "")[:160]))
    return "\n".join(lines)


def execute_agents(args, cfg=None):
    action = str(args.get("action") or "list").strip().lower()
    try:
        if action in ("create", "add", "new"):
            agent = create_agent(args.get("name", ""), args.get("instructions", ""), args.get("role", ""),
                                 args.get("color", ""), cfg=cfg)
            return "Created agent %s (%s).\n%s" % (agent["name"], agent["id"], describe_agent(agent))
        if action in ("list", "all"):
            agents = list_agents()
            if not agents:
                return "No named agents yet. Create one with agents action create and a name and instructions."
            return "Agents (%d):\n%s" % (len(agents), "\n".join("- %s [%s] %s" % (
                a.get("name", ""), a.get("id", ""), ("- " + a.get("role", "")) if a.get("role") else "") for a in agents))
        if action in ("get", "show", "status"):
            agent = get_agent(args.get("name", "") or args.get("id", ""))
            return describe_agent(agent, full=True) if agent else "No agent has that name."
        if action in ("update", "edit", "rename"):
            agent = update_agent(args.get("name", "") or args.get("id", ""), name=args.get("new_name", ""),
                                 instructions=args.get("instructions", ""), role=args.get("role", ""),
                                 color=args.get("color", ""))
            return ("Updated agent %s.\n%s" % (agent["name"], describe_agent(agent))) if agent else "No agent has that name."
        if action in ("delete", "remove"):
            agent = delete_agent(args.get("name", "") or args.get("id", ""))
            return ("Deleted agent %s. Its folder is kept at %s." % (agent["name"], agent.get("folder", ""))) if agent else "No agent has that name."
        if action in ("remember", "save_memory"):
            agent, item = remember(args.get("name", "") or args.get("id", ""), args.get("text", ""))
            return "Saved to %s's memory: %s" % (agent["name"], item["text"])
        if action in ("recall", "memory"):
            agent, items = recall(args.get("name", "") or args.get("id", ""), args.get("query", "") or args.get("text", ""))
            if not agent:
                return "No agent has that name."
            if not items:
                return "%s has no saved memory about that yet." % agent["name"]
            return "%s memory:\n%s" % (agent["name"], "\n".join("- " + item.get("text", "") for item in items))
        if action in ("log", "remember_chat", "history"):
            if action in ("log", "remember_chat"):
                agent = log_history(args.get("name", "") or args.get("id", ""), args.get("question", ""), args.get("answer", ""))
                return ("Saved chat to %s's history." % agent["name"]) if agent else "No agent has that name."
            agent = get_agent(args.get("name", "") or args.get("id", ""))
            if not agent:
                return "No agent has that name."
            history = agent.get("history") or []
            if not history:
                return "%s has no saved chat history yet." % agent["name"]
            return "%s history:\n%s" % (agent["name"], "\n".join(
                "- %s Q: %s | A: %s" % (item.get("time", ""), item.get("question", ""), item.get("answer", "")) for item in history[-10:]))
        if action in ("write_file", "write_note", "save_file"):
            path = write_note(args.get("name", "") or args.get("id", ""), args.get("filename", "note.md"), args.get("content", "") or args.get("text", ""))
            return "Saved the file in the agent folder: %s" % path
        if action in ("files", "list_files"):
            agent = get_agent(args.get("name", "") or args.get("id", ""))
            if not agent:
                return "No agent has that name."
            names = sorted(os.listdir(agent["folder"])) if os.path.isdir(agent.get("folder", "")) else []
            return ("Files for %s (%s): %s" % (agent["name"], agent["folder"], ", ".join(names))) if names else (
                "The folder for %s is empty: %s" % (agent["name"], agent.get("folder", "")))
    except ValueError as exc:
        return str(exc)
    except OSError as exc:
        return "Agent file error: %s" % exc
    return "Unknown agents action. Use create, list, get, update, delete, remember, recall, history, write_file or files."
