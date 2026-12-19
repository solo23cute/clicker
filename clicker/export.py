"""Package a game for the web, phones or PC, or write a console porting guide."""

import json
import os
import re
from pathlib import Path

from . import share

TARGETS = ("web", "mobile", "pc", "console")


def _clean_color(color):
    color = str(color or "#3b82f6").strip()
    if color.startswith("#") and len(color) in (4, 7):
        return color
    return "#3b82f6"


def _title_of(index_text):
    match = re.search(r"<title>(.*?)</title>", index_text, re.S | re.I)
    title = (match.group(1).strip() if match else "My Game") or "My Game"
    return title[:40]


def _icon_svg(accent):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">\n'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="%s"/>'
        '<stop offset="1" stop-color="#a855f7"/></linearGradient></defs>\n'
        '<rect width="128" height="128" rx="28" fill="url(#g)"/>\n'
        '<path d="M50 36 L94 64 L50 92 Z" fill="#ffffff"/>\n</svg>\n' % accent
    )


def _console_guide(title):
    return """# Porting %s to other platforms

Clicker games are HTML5 pages, so they run today on any PC browser and any phone browser.
Here is how to take this game further.

## Works right now
- **PC**: open index.html, or double-click "Play on PC.bat".
- **Phone and tablet**: share the folder with share_folder and open the link or QR code.
- **Web**: zip_folder and upload the folder to any free static web host.

## Modern consoles (Nintendo Switch, PlayStation, Xbox)
- Real console builds need the official maker tools and a licensed developer account.
  Clicker cannot install those for you.
- Easy path: rebuild this game in **Godot** (free, exports to PC and can export to consoles
  with official add-ons), **Unity** (free personal plan) or **GameMaker**.
- Keep the same levels from levels.js and the same rules, then use each engine's
  console export steps. You must own the console's developer status.

## Retro consoles and machines (Atari 2600, NES, Game Boy, C64, MS-DOS)
- Make a small pixel version first: few colors, grid movement, chiptune beeps.
- Free tools: **TIC-80**, **PICO-8** (paid), **GB Studio** (Game Boy), **BATARI BASIC** (NES),
  **Atari Dev Studio**, **DOSBox** for testing.
- Emulators let you test without real hardware. Cartridge writing needs extra hardware.
- Keep the core loop simple: one screen, one goal, one new danger per level.

## Engine port checklist
- [ ] Read levels.js and copy the level data into the engine.
- [ ] Recreate the player controls and the win/lose rules.
- [ ] Add the art from this folder (logo, images) and new sounds.
- [ ] Test with test_project and play every level.
""" % title


def export_game(folder, target="web", accent="#3b82f6"):
    base = Path(os.path.abspath(os.path.expanduser(str(folder or ""))))
    index = base / "index.html"
    if not base.is_dir() or not index.is_file():
        return "That folder has no index.html game file: %s" % base
    target = str(target or "web").strip().lower()
    if target not in TARGETS:
        return "Unknown target '%s'. Use web, mobile, pc or console." % target
    accent = _clean_color(accent)
    text = index.read_text(encoding="utf-8", errors="replace")
    title = _title_of(text)
    lines = ["Exported '%s' (%s) in %s." % (title, target, base)]

    if target == "console":
        (base / "PORTING_GUIDE.md").write_text(_console_guide(title), encoding="utf-8")
        lines.append("Wrote PORTING_GUIDE.md with steps for consoles and retro machines.")
        lines.append("Real console builds (Nintendo, PlayStation, Xbox or old cartridge consoles) need official "
                     "tools, dev kits or emulators that Clicker cannot install. Browser, PC and phone builds work today.")
        return "\n".join(lines)

    if target == "mobile":
        manifest = {
            "name": title, "short_name": title[:12], "start_url": "index.html", "display": "standalone",
            "orientation": "landscape", "background_color": "#070a18", "theme_color": accent,
            "icons": [{"src": "icon.svg", "sizes": "any", "type": "image/svg+xml"}],
        }
        (base / "manifest.webmanifest").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        (base / "icon.svg").write_text(_icon_svg(accent), encoding="utf-8")
        if 'rel="manifest"' not in text:
            text = text.replace(
                "</head>",
                '<link rel="manifest" href="manifest.webmanifest">\n'
                '<meta name="theme-color" content="%s">\n</head>' % accent, 1)
            index.write_text(text, encoding="utf-8")
        (base / "README_MOBILE.txt").write_text(
            "Play on a phone\n"
            "1. Ask Clicker to share this folder (or run share_folder).\n"
            "2. Open the link or QR code on the phone (same Wi-Fi).\n"
            "3. Turn the phone sideways and tap the touch buttons.\n"
            "4. In the browser menu, pick Add to Home Screen for a game icon.\n", encoding="utf-8")
        lines.append("Phone files ready: manifest.webmanifest, icon.svg, README_MOBILE.txt")
    elif target == "pc":
        (base / "Play on PC.bat").write_bytes(b'@echo off\r\nstart "" "%~dp0index.html"\r\n')
        (base / "README_PC.txt").write_text(
            "Play on PC\n"
            "1. Double-click 'Play on PC.bat' or index.html.\n"
            "2. Use the arrow keys or WASD, and Space to jump or act.\n"
            "3. Press F11 in the browser for full screen.\n", encoding="utf-8")
        lines.append("PC launcher ready: Play on PC.bat, README_PC.txt")

    saved, size = share.zip_folder(str(base))
    lines.append("Zip file: %s (%.1f KB). Send it to any PC or phone." % (saved, size / 1024.0))
    lines.append("To play on a phone on the same Wi-Fi, call share_folder on this folder.")
    return "\n".join(lines)
