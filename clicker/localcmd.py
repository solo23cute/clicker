"""OpenSky-style local commands that run fast with no AI call."""

import datetime
import os
import re
import time

from . import automation, screen as screen_mod

LAST_NUMBERS = []
_SCROLL_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_OPEN_APPS = {
    "calculator": "calc.exe", "calc": "calc.exe", "notepad": "notepad.exe", "paint": "mspaint.exe",
    "mspaint": "mspaint.exe", "explorer": "explorer.exe", "file explorer": "explorer.exe",
    "cmd": "cmd.exe", "command prompt": "cmd.exe", "powershell": "powershell.exe",
    "browser": "msedge", "edge": "msedge", "chrome": "chrome", "word": "winword",
    "excel": "excel", "powerpoint": "powerpnt", "task manager": "taskmgr.exe",
}


def _clip(text, limit=120):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def format_controls(controls):
    rows = []
    for i, c in enumerate(controls, 1):
        rows.append("%d. %s '%s'" % (i, c.get("type") or "Control", _clip(c.get("name", ""), 50)))
    return rows


def number_marks(controls, vx, vy, vw, vh):
    """Turn controls (screen pixels) into numbered circle marks on the 0-1000 overlay scale."""
    marks = []
    small = float(min(vw, vh)) or 1.0
    for i, c in enumerate(controls, 1):
        marks.append({
            "type": "circle",
            "x": round((c["x"] - vx) / float(vw) * 1000.0, 1),
            "y": round((c["y"] - vy) / float(vh) * 1000.0, 1),
            "radius": round(max(2.8, min(7.5, max(c.get("w", 40), c.get("h", 24)) * 0.7 / small * 1000.0)), 2),
            "label": str(i),
            "color": "amber",
        })
    return marks


def try_local(text, cfg, annotate=None):
    """Run a simple command locally. Return the reply text, or None to send it to the AI."""
    global LAST_NUMBERS
    raw = (text or "").strip()
    low = raw.lower().strip(" .!?")
    if not raw:
        return None
    allow_control = bool(cfg.get("allow_control", True))

    if low in ("what time is it", "what's the time", "what is the time", "time"):
        return "It is %s." % datetime.datetime.now().strftime("%I:%M %p").lstrip("0")
    if low in ("what's the date", "what is the date", "what is today's date", "what's today's date",
               "what day is it", "date", "what is today"):
        return "Today is %s." % datetime.datetime.now().strftime("%A %d %B %Y").replace(" 0", " ")
    if low in ("screenshot", "take a screenshot", "take screenshot", "screen shot", "capture screen", "capture the screen"):
        if not cfg.get("allow_files", True):
            return None
        folder = os.path.join(os.path.expanduser("~"), "Pictures", "Clicker")
        target = os.path.join(folder, "screenshot_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
        saved, width, height = screen_mod.save_screenshot(target)
        try:
            os.startfile(saved)
        except Exception:
            pass
        return "Saved the screenshot to %s (%d x %d) and opened it." % (saved, width, height)

    wants_control = (low in ("show numbers", "show numbers on screen", "number the buttons", "show numbers please")
                     or low.startswith(("scroll ", "click ", "press ", "type", "open ", "launch ", "start ", "lock")))
    if wants_control and not allow_control:
        return None

    if low in ("show numbers", "show numbers on screen", "number the buttons", "show numbers please"):
        controls = automation.list_controls(40)
        if not controls:
            return None
        from .screen import virtual_screen
        vx, vy, vw, vh = virtual_screen()
        LAST_NUMBERS = controls
        if annotate:
            try:
                annotate(number_marks(controls, vx, vy, vw, vh))
            except Exception:
                pass
        rows = format_controls(controls)[:20]
        return "I numbered %d clickable controls on the active window. Say 'click 2' to click one.\n%s" % (
            len(rows), "\n".join(rows))

    m = re.match(r"^click\s+(?:number\s+|#)?(\d+)$", low)
    if m:
        n = int(m.group(1))
        if 1 <= n <= len(LAST_NUMBERS):
            c = LAST_NUMBERS[n - 1]
            automation.click(int(c["x"]), int(c["y"]))
            return "Clicked %d: %s '%s'." % (n, c.get("type", "Control"), _clip(c.get("name", ""), 60))
        return "I have no button number %d. Say 'show numbers' first." % n

    m = re.match(r"^(?:open|launch|start)\s+(?:the\s+)?(.+)$", low)
    if m:
        app = m.group(1).strip()
        if app in _OPEN_APPS:
            try:
                os.startfile(_OPEN_APPS[app])
            except Exception:
                return None
            return "Opened %s." % app
        return None

    m = re.match(r"^scroll\s+(up|down)(?:\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten))?$", low)
    if m:
        amount = _SCROLL_WORDS.get(m.group(2) or "3", m.group(2) or "3")
        try:
            amount = max(1, min(15, int(amount)))
        except (TypeError, ValueError):
            amount = 3
        automation.scroll(amount if m.group(1) == "up" else -amount)
        return "Scrolled %s." % m.group(1)

    m = re.match(r"^press\s+(.+)$", low)
    if m:
        combo = m.group(1).strip()
        try:
            automation.press_key(combo)
        except Exception:
            return None
        return "Pressed %s." % combo

    m = re.match(r"^type\s*[:\-]\s*(.+)$", raw, re.I) or re.match(r"^type\s+[\"'](.+)[\"']$", raw, re.I)
    if m:
        automation.type_text(m.group(1))
        return "Typed it."

    if low in ("lock the pc", "lock my pc", "lock screen", "lock my computer", "lock the computer",
               "lock the screen", "lock pc"):
        automation.lock_screen()
        return "Locked the PC."
    return None
