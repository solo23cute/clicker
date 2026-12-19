"""Smart home control through Home Assistant (no extra packages).

Set the URL and a long-lived token in Panel > Home > Smart home, or with the
HOME_ASSISTANT_URL and HOME_ASSISTANT_TOKEN environment variables.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

SERVICE_MAP = {
    "light": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "switch": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "fan": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "input_boolean": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "automation": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "climate": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "media_player": {"on": "turn_on", "off": "turn_off", "toggle": "toggle"},
    "cover": {"on": "open_cover", "off": "close_cover"},
}

BLOCKED_DOMAINS = ("lock",)


class HomeError(Exception):
    """A smart home error the user can read."""


def settings(cfg):
    cfg = cfg or {}
    url = str(cfg.get("ha_url") or os.environ.get("HOME_ASSISTANT_URL") or os.environ.get("HASS_URL") or "").strip()
    token = str(cfg.get("ha_token") or os.environ.get("HOME_ASSISTANT_TOKEN") or os.environ.get("HASS_TOKEN") or "").strip()
    return url.rstrip("/"), token


def configured(cfg):
    url, token = settings(cfg)
    return bool(url and token)


def _need(cfg):
    url, token = settings(cfg)
    if not url or not token:
        raise HomeError(
            "Home Assistant is not set up yet. Open Clicker Panel > Home > Smart home and add your "
            "Home Assistant URL and a long-lived access token from your Home Assistant profile. "
            "You can also set HOME_ASSISTANT_URL and HOME_ASSISTANT_TOKEN."
        )
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HomeError("The Home Assistant URL must start with http:// or https://.")
    return url, token


def _request_json(cfg, path, method="GET", payload=None):
    url, token = _need(cfg)
    data = None
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url + "/api" + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise HomeError("Home Assistant refused the token (error %d). Check the long-lived token in Smart home settings." % exc.code)
        if exc.code == 404:
            raise HomeError("Home Assistant could not find that item or service (error 404). Check the entity name.")
        raise HomeError("Home Assistant returned error %d." % exc.code)
    except urllib.error.URLError as exc:
        raise HomeError("Cannot reach Home Assistant at %s. Check the URL, Wi-Fi and that Home Assistant is running. (%s)" % (url, exc.reason))
    except TimeoutError:
        raise HomeError("Home Assistant took too long to answer. Check that the server is running and try again.")
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError:
        raise HomeError("Home Assistant sent a reply that is not valid JSON.")


def status(cfg):
    info = _request_json(cfg, "/config")
    if not isinstance(info, dict):
        info = {}
    place = str(info.get("location_name") or "Home").strip() or "Home"
    version = str(info.get("version") or "").strip()
    if version:
        return "Home Assistant is connected: %s (version %s)." % (place, version)
    return "Home Assistant is connected: %s." % place


def list_states(cfg):
    data = _request_json(cfg, "/states")
    return data if isinstance(data, list) else []


def _label(entity):
    attrs = entity.get("attributes") if isinstance(entity, dict) else None
    if isinstance(attrs, dict) and attrs.get("friendly_name"):
        return str(attrs.get("friendly_name"))
    return str(entity.get("entity_id") or "").split(".", 1)[-1].replace("_", " ")


def _summary(entity):
    eid = str(entity.get("entity_id") or "")
    state = str(entity.get("state") or "unknown")
    text = "%s (%s): %s" % (_label(entity), eid, state)
    attrs = entity.get("attributes") if isinstance(entity.get("attributes"), dict) else {}
    extra = []
    if isinstance(attrs.get("brightness"), (int, float)):
        extra.append("brightness %d%%" % int(round(attrs["brightness"] * 100 / 255.0)))
    if attrs.get("temperature") is not None:
        extra.append("target %s" % attrs["temperature"])
    if attrs.get("current_temperature") is not None:
        extra.append("now %s" % attrs["current_temperature"])
    if attrs.get("unit_of_measurement"):
        extra.append("unit %s" % attrs["unit_of_measurement"])
    if extra:
        text += " (" + ", ".join(extra) + ")"
    return text


def list_entities(cfg, domain="", query="", limit=40):
    domain = str(domain or "").strip().lower().rstrip(".")
    query = str(query or "").strip().lower()
    rows = []
    for entity in list_states(cfg):
        if not isinstance(entity, dict):
            continue
        eid = str(entity.get("entity_id") or "")
        if domain and not eid.lower().startswith(domain + "."):
            continue
        if query and query not in eid.lower() and query not in _label(entity).lower():
            continue
        rows.append(_summary(entity))
    if not rows:
        what = (" %s" % domain) if domain else ""
        extra = (' matching "%s"' % query) if query else ""
        return "No Home Assistant%s devices found%s." % (what, extra)
    total = len(rows)
    try:
        limit = max(1, min(100, int(limit or 40)))
    except (TypeError, ValueError):
        limit = 40
    lines = rows[:limit]
    head = "Home Assistant devices (%d shown of %d):" % (len(lines), total)
    return head + "\n- " + "\n- ".join(lines)


def get_state(cfg, entity_id):
    entity_id = str(entity_id or "").strip().lower()
    if not entity_id or "." not in entity_id:
        raise HomeError("Give an entity_id like light.kitchen.")
    entity = _request_json(cfg, "/states/" + urllib.parse.quote(entity_id, safe="."))
    if not isinstance(entity, dict):
        raise HomeError("Home Assistant did not return that entity.")
    return _summary(entity)


def call_service(cfg, domain, service, data):
    domain = str(domain or "").strip().lower()
    service = str(service or "").strip().lower()
    if not domain or not service:
        raise HomeError("Give a domain and service for Home Assistant.")
    _request_json(cfg, "/services/%s/%s" % (domain, service), method="POST", payload=data or {})
    return "%s.%s was sent to Home Assistant." % (domain, service)


def _domain_of(entity_id):
    return str(entity_id or "").strip().lower().split(".", 1)[0]


def change_state(cfg, action, entity_id):
    action = str(action or "").strip().lower()
    entity_id = str(entity_id or "").strip().lower()
    if not entity_id or "." not in entity_id:
        raise HomeError("Give an entity_id like light.kitchen or switch.tv.")
    domain = _domain_of(entity_id)
    if domain in BLOCKED_DOMAINS:
        raise HomeError("Unlocking doors and locks is blocked for safety. Use the Home Assistant app.")
    if domain in ("scene", "script"):
        if action not in ("on", "scene", "script"):
            raise HomeError("Scenes and scripts use action scene or script to run.")
        call_service(cfg, domain, "turn_on", {"entity_id": entity_id})
    else:
        services = SERVICE_MAP.get(domain)
        if not services or action not in services:
            raise HomeError("Clicker cannot use action %s on %s devices. Supported: light, switch, fan, input_boolean, automation, climate, media_player, cover, scene, script." % (action, domain))
        call_service(cfg, domain, services[action], {"entity_id": entity_id})
    try:
        return "Done. " + get_state(cfg, entity_id)
    except HomeError:
        return "Sent %s to %s. Home Assistant accepted the command." % (action, entity_id)


def set_brightness(cfg, entity_id, brightness):
    entity_id = str(entity_id or "").strip().lower()
    if not entity_id.startswith("light."):
        raise HomeError("Brightness works on a light entity, like light.living_room.")
    try:
        value = float(brightness)
    except (TypeError, ValueError):
        raise HomeError("Give brightness as a percent from 0 to 100.")
    value = max(0.0, min(100.0, value))
    call_service(cfg, "light", "turn_on", {"entity_id": entity_id, "brightness_pct": value})
    try:
        return "Set brightness to %d%%. %s" % (int(round(value)), get_state(cfg, entity_id))
    except HomeError:
        return "Asked Home Assistant to set %s brightness to %d%%." % (entity_id, int(round(value)))


def set_temperature(cfg, entity_id, temperature):
    entity_id = str(entity_id or "").strip().lower()
    if not entity_id.startswith("climate."):
        raise HomeError("Temperature works on a climate entity, like climate.living_room.")
    try:
        value = float(temperature)
    except (TypeError, ValueError):
        raise HomeError("Give the temperature as a number.")
    if value < 5 or value > 40:
        raise HomeError("Temperature must be between 5 and 40.")
    call_service(cfg, "climate", "set_temperature", {"entity_id": entity_id, "temperature": value})
    try:
        return "Set temperature to %s. %s" % (value, get_state(cfg, entity_id))
    except HomeError:
        return "Asked Home Assistant to set %s temperature to %s." % (entity_id, value)


def execute_tool(action, args, cfg):
    args = args if isinstance(args, dict) else {}
    action = str(action or "list").strip().lower()
    if action in ("status", "ping", "check"):
        return status(cfg)
    if action in ("list", "entities", "devices", "search"):
        return list_entities(cfg, args.get("domain", ""), args.get("query", ""), args.get("limit", 40))
    if action in ("state", "get"):
        return get_state(cfg, args.get("entity_id", ""))
    if action in ("on", "off", "toggle"):
        return change_state(cfg, action, args.get("entity_id", ""))
    if action in ("scene", "script", "run"):
        return change_state(cfg, action, args.get("entity_id", ""))
    if action == "brightness":
        return set_brightness(cfg, args.get("entity_id", ""), args.get("brightness"))
    if action == "temperature":
        return set_temperature(cfg, args.get("entity_id", ""), args.get("temperature"))
    if action == "service":
        domain = str(args.get("domain") or "").strip().lower()
        service = str(args.get("service") or "").strip().lower()
        if domain in BLOCKED_DOMAINS:
            raise HomeError("Lock services are blocked for safety. Use the Home Assistant app.")
        data = args.get("data") if isinstance(args.get("data"), dict) else {}
        if args.get("entity_id"):
            data = dict(data)
            data["entity_id"] = str(args["entity_id"]).strip()
        return call_service(cfg, domain, service, data)
    raise HomeError("Unknown smart home action. Use status, list, state, on, off, toggle, brightness, temperature, scene, script or service.")
