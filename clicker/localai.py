"""Local Ollama model control for Clicker: status, installed models, loaded models and model pull."""

import json
import os
import urllib.error
import urllib.request

from .config import PROVIDERS


def ollama_base(cfg=None):
    raw = os.environ.get("OLLAMA_HOST") or os.environ.get("OLLAMA_URL") or ""
    if not raw:
        base = str((cfg or {}).get("base_url") or "")
        if "11434" in base and "localhost" in base or "127.0.0.1" in base:
            raw = base
    if not raw:
        raw = "http://localhost:11434"
    raw = raw.strip().rstrip("/")
    if raw.endswith("/v1"):
        raw = raw[:-3]
    if "://" not in raw:
        raw = "http://" + raw
    return raw


def fetch_json(url, payload=None, timeout=15):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        body = res.read().decode("utf-8", "replace")
    return json.loads(body) if body.strip() else {}


def get_status(cfg=None, fetcher=None):
    base = ollama_base(cfg)
    fetcher = fetcher or fetch_json
    try:
        tags = fetcher(base + "/api/tags")
    except Exception as exc:
        return {"ok": False, "url": base, "error": str(exc)[:180], "models": [], "running": []}
    models = []
    for item in (tags.get("models") if isinstance(tags, dict) else []) or []:
        if not isinstance(item, dict):
            continue
        models.append({
            "name": item.get("name") or item.get("model") or "",
            "size_gb": round(float(item.get("size") or 0) / (1024.0 ** 3), 2),
            "modified": str(item.get("modified_at") or "")[:19],
        })
    running = []
    try:
        ps = fetcher(base + "/api/ps")
        for item in (ps.get("models") if isinstance(ps, dict) else []) or []:
            if isinstance(item, dict):
                running.append(item.get("name") or item.get("model") or "")
    except Exception:
        running = []
    return {"ok": True, "url": base, "error": "", "models": models, "running": running}


def pull_model(name, cfg=None, fetcher=None):
    name = " ".join(str(name or "").split()).strip()
    if not name:
        raise ValueError("Give the model name to pull, like qwen2.5:7b.")
    base = ollama_base(cfg)
    fetcher = fetcher or fetch_json
    result = fetcher(base + "/api/pull", {"name": name, "stream": False}, timeout=600)
    status = result.get("status", "done") if isinstance(result, dict) else "done"
    return "Pull finished for %s (%s)." % (name, status)


def format_status(info):
    if not info.get("ok"):
        return ("Ollama is not reachable at %s. Install Ollama from https://ollama.com/download and open it, "
                "or start it with 'ollama serve'. (%s)" % (info.get("url", ""), info.get("error", "")))
    models = info.get("models") or []
    running = info.get("running") or []
    lines = ["Ollama is running at %s." % info.get("url", "")]
    if models:
        lines.append("Installed models (%d):" % len(models))
        for item in models:
            lines.append("- %s%s%s" % (item["name"], (" (%.1f GB)" % item["size_gb"]) if item.get("size_gb") else "",
                                       " [loaded]" if item["name"] in running else ""))
    else:
        lines.append("No models installed yet. Pull one with local_ai action pull, for example qwen2.5vl:7b.")
    if running:
        lines.append("Loaded now: " + ", ".join(running))
    lines.append("Pick Ollama in Settings, or use local_ai to pull models before you go offline.")
    return "\n".join(lines)


def execute_local_ai(args, cfg=None):
    action = str(args.get("action") or "status").strip().lower()
    if action in ("status", "check", "info", "models", "list"):
        info = get_status(cfg)
        if action in ("models", "list") and info.get("ok"):
            models = info.get("models") or []
            if not models:
                return "No Ollama models installed yet. Use local_ai action pull with a model name."
            return "\n".join("- %s%s" % (item["name"], (" (%.1f GB)" % item["size_gb"]) if item.get("size_gb") else "")
                             for item in models)
        return format_status(info)
    if action in ("pull", "download", "install"):
        try:
            return pull_model(args.get("model", "") or args.get("name", ""), cfg)
        except Exception as exc:
            return "Could not pull the Ollama model: %s" % str(exc)[:180]
    if action in ("recommend", "recommendations"):
        return ("Recommended free local Ollama models:\n"
                "- qwen2.5vl:7b: general chat, vision and tools (about 6 GB).\n"
                "- qwen2.5:7b: fast chat and tools (about 4.7 GB).\n"
                "- qwen3:8b: stronger reasoning (about 5 GB).\n"
                "- gemma3:4b: small and fast for 8 GB RAM PCs (about 3.3 GB).\n"
                "Pull one with local_ai action pull.")
    return "Unknown local_ai action. Use status, models, pull or recommend."
