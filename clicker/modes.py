"""Action modes and safety gate inspired by Freefall, Skydive and HeyClicky.

Modes:
  drive       - normal Clicker: moves the pointer and types with the real mouse and keyboard.
  guide       - explains and points only; never clicks, types or changes anything.
  dry_run     - plans each step and reports it; never acts.
  background  - tries to press or type through Windows accessibility without moving the pointer.
"""

import json
import re
import time

MODES = ("drive", "guide", "dry_run", "background")
MODE_LABELS = {
    "drive": "Drive (real mouse and keyboard)",
    "guide": "Guide (explain and point only)",
    "dry_run": "Dry-run (plan only, no actions)",
    "background": "Background (act without moving the pointer when Windows allows it)",
}
SPEEDS = {"deliberate": 0.45, "balanced": 0.12, "fast": 0.0}
SPEED_LABELS = {"deliberate": "Deliberate (slower, easy to follow)", "balanced": "Balanced", "fast": "Fast"}
GUIDE_MESSAGE = ("Guide mode is on. Clicker explains and points, but it never clicks or types. "
                 "Tell the user the steps and use annotate_screen or show_numbers to mark where to click.")
DRY_MESSAGE = "Dry-run mode is on. Clicker did not act."

_ACTING = {
    "move_mouse", "click", "drag_mouse", "type_text", "press_key", "scroll",
    "open_app", "open_url", "open_file", "set_clipboard", "focus_window", "close_window",
    "lock_screen", "media", "write_file", "replace_in_file", "make_folder", "rename_file",
    "copy_file", "move_file", "delete_file", "run_command", "zip_folder", "create_project",
    "make_game", "make_game_from_idea", "add_game_level", "remake_game", "create_image",
    "make_game_art", "make_design", "create_3d_model", "image_to_3d", "edit_image",
    "export_game", "share_folder", "stop_share", "click_number", "drag_mouse",
    "bluetooth_audio", "phone_assistant",
}
_BACKGROUND_BLOCK = {"press_key", "scroll", "drag_mouse", "move_mouse"}
_READ_ONLY_HOME = {"status", "list", "state"}
_MUTATING_KNOWLEDGE = {"add_file", "learn_file", "ingest_file", "file", "learn", "add_document",
                       "add_text", "note", "text", "save", "delete", "remove", "forget", "clear", "reset"}
_CREDENTIAL_RE = re.compile(
    r"\b(password|passcode|pass phrase|pin\s*code|cvv|cvc|credit card|card number|social security|\bssn\b|"
    r"api[ -]?key|secret key|recovery code|one[ -]?time code|2fa code)\b", re.I)


def normalize_mode(value):
    raw = str(value or "drive").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {"dryrun": "dry_run", "dry": "dry_run", "plan": "dry_run", "bg": "background",
               "normal": "drive", "act": "drive", "explain": "guide", "no_act": "guide", "noact": "guide"}
    raw = aliases.get(raw, raw)
    return raw if raw in MODES else "drive"


def current_mode(cfg):
    return normalize_mode((cfg or {}).get("action_mode", "drive"))


def current_speed(cfg):
    raw = str((cfg or {}).get("action_speed", "balanced")).strip().lower()
    return raw if raw in SPEEDS else "balanced"


def action_delay(cfg):
    return SPEEDS.get(current_speed(cfg), SPEEDS["balanced"])


def set_mode(cfg, mode):
    mode = normalize_mode(mode)
    cfg["action_mode"] = mode
    return mode


def set_speed(cfg, speed):
    raw = str(speed or "").strip().lower()
    if raw not in SPEEDS:
        raise ValueError("Use deliberate, balanced or fast for the action speed.")
    cfg["action_speed"] = raw
    return raw


def mode_summary(cfg):
    cfg = cfg or {}
    mode = current_mode(cfg)
    speed = current_speed(cfg)
    model_speed = str(cfg.get("model_speed") or "default").strip().lower()
    if model_speed not in ("default", "fastest"):
        model_speed = "default"
    lines = [
        "Action mode: %s" % MODE_LABELS.get(mode, mode),
        "Action speed: %s" % SPEED_LABELS.get(speed, speed),
        "Model speed preference: %s (real speed depends on your AI provider and key)." % (
            "Fastest" if model_speed == "fastest" else "Default"),
        "Safety gate: %s. Clicker asks before sending mail, deleting files, running commands or typing credentials." % (
            "on" if cfg.get("safety_gate", True) else "off"),
        "Quick switch: say guide mode, dry run, background mode or drive mode.",
    ]
    if mode == "guide":
        lines.append("Guide mode explains and points. It never clicks or types.")
    elif mode == "dry_run":
        lines.append("Dry-run mode plans the steps and reports them. It never clicks, types or changes files.")
    elif mode == "background":
        lines.append("Background mode tries Windows accessibility for clicks and text so the pointer stays still. "
                     "Keys, scrolling and dragging need Drive mode.")
    return "\n".join(lines)


def describe_action(name, args):
    args = args if isinstance(args, dict) else {}
    text = json.dumps(args, ensure_ascii=False, default=str)
    if len(text) > 240:
        text = text[:237] + "..."
    return "%s %s" % (name, text)


def mode_block(name, args, cfg):
    """Return a block message when the current mode does not allow this tool."""
    mode = current_mode(cfg)
    args = args if isinstance(args, dict) else {}
    if name in ("computer_mode", "annotate_screen", "show_numbers", "take_screenshot", "list_windows",
                "system_info", "get_weather", "web_search", "open_webpage", "daily_briefing",
                "get_news", "deep_research", "local_ai", "mcp", "recall", "list_skills", "get_skill",
                "timer", "schedule", "notes", "device_status", "knowledge", "suggestions", "agents"):
        if name == "knowledge" and str(args.get("action", "")).lower() in _MUTATING_KNOWLEDGE and mode in ("guide", "dry_run"):
            if mode == "guide":
                return GUIDE_MESSAGE
            return "%s Planned step: %s" % (DRY_MESSAGE, describe_action(name, args))
        if name in ("agents", "suggestions") and str(args.get("action", "")).lower() in ("create", "delete", "update", "write_file", "remember", "accept", "adjust") and mode in ("guide", "dry_run"):
            if mode == "guide":
                return GUIDE_MESSAGE
            return "%s Planned step: %s" % (DRY_MESSAGE, describe_action(name, args))
        return None
    if mode == "drive":
        return None
    if name == "home_assistant" and str(args.get("action", "list")).lower() in _READ_ONLY_HOME:
        return None
    acting = name in _ACTING or name in CONTROL_EXTRA
    if mode == "guide":
        if acting:
            return GUIDE_MESSAGE
        return None
    if mode == "dry_run":
        if acting:
            return "%s Planned step: %s" % (DRY_MESSAGE, describe_action(name, args))
        return None
    if mode == "background":
        if name in _BACKGROUND_BLOCK:
            return ("Background mode is on, so Clicker does not move the pointer or press keys in the target app. "
                    "Switch to Drive mode for this step, or use click and type_text which Background mode can send "
                    "through Windows accessibility.")
        if name == "click":
            return None
        if name == "type_text":
            return None
    return None


CONTROL_EXTRA = {"gmail", "accounts", "github_repo"}


def sensitive_reason(name, args):
    """Return why an action needs user confirmation, or an empty string."""
    args = args if isinstance(args, dict) else {}
    if name == "delete_file":
        return "delete a file or folder"
    if name == "run_command":
        return "run a command on the PC"
    if name == "gmail" and str(args.get("action", "")).lower() in ("send", "reply"):
        return "send an email"
    if name in ("type_text", "set_clipboard", "write_file"):
        text = str(args.get("text") if name != "write_file" else args.get("content") or args.get("text") or "")
        if _CREDENTIAL_RE.search(text):
            return "type or save passwords, keys or card details"
    if name == "open_url":
        url = str(args.get("url", "")).lower()
        if any(word in url for word in ("checkout", "payment", "paypal.com/checkout", "billing", "purchase")):
            return "open a payment or checkout page"
    return ""


class EscTracker:
    """Two Esc presses within the time window stop the current task, like Freefall."""

    def __init__(self, window=1.0):
        self.window = float(window)
        self.last = 0.0

    def reset(self):
        self.last = 0.0

    def hit(self, now=None):
        now = time.monotonic() if now is None else float(now)
        if self.last and (now - self.last) <= self.window:
            self.last = 0.0
            return True
        self.last = now
        return False
