"""Device status from phones, tablets and computers connected to Clicker."""

import json
import os
import threading
from datetime import datetime

from .config import data_dir

_LOCK = threading.RLock()


def devices_path():
    override = (os.environ.get("CLICKER_DEVICES") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "devices.json")


def _now():
    return datetime.now().replace(microsecond=0)


def _load():
    try:
        with open(devices_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("devices"), dict):
            return data
    except (OSError, ValueError):
        pass
    return {"devices": {}}


def _save(data):
    path = devices_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _kind(value):
    value = str(value or "").strip().lower()
    if value in ("pc", "desktop", "computer", "laptop", "windows", "mac"):
        return "computer"
    if value == "tablet":
        return "tablet"
    return "phone"


def _num(value):
    try:
        if value is None or value == "":
            return None
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def report_device(device_id, name="", kind="phone", platform="", data=None):
    device_id = " ".join(str(device_id or "").split())[:80]
    if not device_id:
        raise ValueError("A device id is needed.")
    data = data if isinstance(data, dict) else {}
    now = _now()
    with _LOCK:
        store = _load()
        old = store["devices"].get(device_id, {})
        entry = {
            "id": device_id,
            "name": " ".join(str(name or old.get("name") or "Phone").split())[:80],
            "kind": _kind(kind or old.get("kind") or "phone"),
            "platform": " ".join(str(platform or old.get("platform") or "").split())[:60],
            "last_seen": now.isoformat(),
            "first_seen": old.get("first_seen") or now.isoformat(),
            "battery": _num(data.get("battery", old.get("battery"))),
            "charging": bool(data.get("charging", old.get("charging", False))),
            "storage_free_gb": _num(data.get("storage_free_gb", old.get("storage_free_gb"))),
            "storage_total_gb": _num(data.get("storage_total_gb", old.get("storage_total_gb"))),
            "apps": int(data.get("apps", old.get("apps", 0)) or 0),
            "model": " ".join(str(data.get("model", old.get("model", ""))).split())[:100],
            "ip": " ".join(str(data.get("ip", old.get("ip", ""))).split())[:60],
        }
        store["devices"][device_id] = entry
        if len(store["devices"]) > 40:
            ordered = sorted(store["devices"].items(), key=lambda kv: str(kv[1].get("last_seen", "")))
            for key, _ in ordered[:-40]:
                store["devices"].pop(key, None)
        _save(store)
    return entry


def _age_text(last_seen):
    try:
        when = datetime.fromisoformat(str(last_seen))
    except (TypeError, ValueError):
        return "unknown time"
    delta = (_now() - when).total_seconds()
    if delta < 0:
        delta = 0
    if delta < 90:
        return "just now"
    if delta < 3600:
        return "%d min ago" % int(delta // 60)
    if delta < 86400:
        return "%d hr ago" % int(delta // 3600)
    return "%d days ago" % int(delta // 86400)


def list_devices(max_entries=20):
    with _LOCK:
        items = [dict(item) for item in _load()["devices"].values()]
    items.sort(key=lambda item: str(item.get("last_seen", "")), reverse=True)
    out = []
    for item in items[:max(1, min(50, int(max_entries or 20)))]:
        online = False
        try:
            online = (_now() - datetime.fromisoformat(str(item.get("last_seen", "")))).total_seconds() <= 180
        except (TypeError, ValueError):
            online = False
        item["online"] = online
        out.append(item)
    return out


def describe_device(item):
    kind = item.get("kind") or "phone"
    state = "online" if item.get("online") else "last seen " + _age_text(item.get("last_seen"))
    bits = [state]
    if item.get("battery") is not None and item.get("battery") >= 0:
        b = "battery %d%%" % int(item["battery"])
        if item.get("charging"):
            b += " (charging)"
        bits.append(b)
    if item.get("storage_free_gb") is not None and item.get("storage_total_gb") is not None:
        bits.append("storage %g GB free of %g GB" % (float(item["storage_free_gb"]), float(item["storage_total_gb"])))
    if item.get("model"):
        bits.append(str(item["model"]))
    return "%s (%s): %s" % (item.get("name") or kind.title(), kind, ", ".join(bits))


def devices_summary():
    items = list_devices()
    if not items:
        return ("No phones or tablets have reported to Clicker yet. Open the Clicker phone page or Android app "
                "on the same Wi-Fi and connect to this PC.")
    return "Connected devices (%d): " % len(items) + " | ".join(describe_device(item) for item in items)


def execute_device_status(args):
    action = str(args.get("action") or "list").strip().lower()
    if action in ("list", "all", "devices", "status"):
        return devices_summary()
    if action in ("pc", "computer"):
        from . import tools
        return "PC status:\n" + tools.system_info()
    return "Unknown device action. Use list or pc."
