"""Tools that let Clicker act on the PC and the web. Each tool returns text for the AI."""

import base64
import ctypes
import fnmatch
import html
import json
import os
import random
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

from . import agents, artkit, automation, coding, designkit, devices, export as export_mod, gamekit, homekit, knowledge, localai, localcmd, mcp, media, memory, modes, model3d, news, notebook, research, screen as screen_mod, share as share_mod, streamer, suggestions, timers, workflows
from .config import DEFAULT_IMAGE_ENDPOINT, output_dir, save_config
from .prompt import to_screen
from .screen import virtual_screen

CREATE_NO_WINDOW = 0x08000000

APP_ALIASES = {
    "calculator": "calc",
    "calc": "calc",
    "file explorer": "explorer",
    "files": "explorer",
    "explorer": "explorer",
    "notepad": "notepad",
    "paint": "mspaint",
    "mspaint": "mspaint",
    "settings": "ms-settings:",
    "command prompt": "cmd",
    "cmd": "cmd",
    "powershell": "powershell",
    "terminal": "wt",
    "browser": "msedge",
    "edge": "msedge",
    "chrome": "chrome",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vs code": "code",
    "vscode": "code",
}

_DANGER_PATTERNS = [
    r"\bformat\b",
    r"\bdiskpart\b",
    r"\bclear-disk\b",
    r"\binitialize-disk\b",
    r"\bremove-partition\b",
    r"\brunas\b",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\bstop-computer\b",
    r"\bdel\b[^\n]*/s[^\n]*\b[a-z]:\\?(\s|$)",
    r"\brd\b[^\n]*/s[^\n]*\b[a-z]:\\?(\s|$)",
    r"remove-item\b[^\n]*-recurse[^\n]*\b[a-z]:\\(['\"]?\s|$)",
    r"\breg\s+delete\b[^\n]*\b(hklm|hkcu)\\?\s*($|\s)",
]

CONTROL_TOOLS = {
    "move_mouse", "click", "type_text", "press_key", "scroll", "wait",
    "open_app", "open_url", "open_file", "set_clipboard",
    "focus_window", "close_window", "lock_screen", "annotate_screen",
    "show_numbers", "click_number", "bluetooth_audio", "drag_mouse", "phone_assistant", "media",
}
FILE_TOOLS = {
    "list_files", "read_file", "write_file", "create_image", "take_screenshot",
    "search_files", "make_folder", "copy_file", "move_file", "delete_file",
    "make_game", "make_game_from_idea", "add_game_level", "remake_game", "create_3d_model", "image_to_3d",
    "create_project", "rename_file",
    "make_design", "make_game_art", "zip_folder", "share_folder",
    "replace_in_file", "search_in_files", "project_overview", "test_project", "game_design_doc",
    "get_repo", "export_game", "streamer_coach", "edit_image", "deep_research",
}

_NUMBERED = []

_WEATHER_CODES = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "fog with frost", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow",
    77: "snow grains", 80: "light showers", 81: "showers", 82: "heavy showers",
    85: "snow showers", 86: "snow showers", 95: "thunderstorm",
    96: "thunderstorm with hail", 99: "thunderstorm with hail",
}

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def _obj(properties, required):
    return {"type": "object", "properties": properties, "required": required}


_NUM = {"type": "number"}
_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}


def tool_schemas():
    """OpenAI-style tool list for the model."""
    style_list = ", ".join(artkit.style_names())
    specs = [
        ("move_mouse", "Move the mouse pointer to a place on the screen. x and y use the 0 to 1000 scale of the screenshot.",
         _obj({"x": _INT, "y": _INT}, ["x", "y"])),
        ("click", "Click the mouse. Give x and y (0 to 1000) to move there first. button is left, right or middle. Set double to true for a double click.",
         _obj({"x": _INT, "y": _INT, "button": {"type": "string", "enum": ["left", "right", "middle"]}, "double": _BOOL}, [])),
        ("drag_mouse", "Drag with the mouse, like moving a file, selecting text or using a slider. Give from_x and from_y where to press, and to_x and to_y where to let go, all on the 0 to 1000 screenshot scale. Optional duration in seconds (0.1 to 5) and button left, right or middle.",
         _obj({"from_x": _INT, "from_y": _INT, "to_x": _INT, "to_y": _INT, "duration": _NUM, "button": {"type": "string", "enum": ["left", "right", "middle"]}}, ["from_x", "from_y", "to_x", "to_y"])),
        ("type_text", "Type text into the app that has the keyboard focus. Newlines press Enter.",
         _obj({"text": _STR}, ["text"])),
        ("press_key", "Press a key or key combo, for example enter, tab, esc, ctrl+s, alt+tab, win+r, ctrl+c, volumeup, volumedown, mute, playpause, nexttrack, prevtrack. For PC games, set hold to keep the key down for a number of seconds (0 to 5), like keys 'd' with hold 1.5 to walk right.",
         _obj({"keys": _STR, "hold": _NUM}, ["keys"])),
        ("scroll", "Scroll the mouse wheel. Positive amount scrolls up, negative scrolls down. Optional x and y (0 to 1000).",
         _obj({"amount": _NUM, "x": _INT, "y": _INT}, ["amount"])),
        ("wait", "Wait a few seconds for an app or page to load. Between 0.2 and 5 seconds.",
         _obj({"seconds": _NUM}, ["seconds"])),
        ("open_app", "Open an app by name, for example notepad, calc, mspaint, explorer, cmd, msedge, chrome, code, winword.",
         _obj({"name": _STR}, ["name"])),
        ("open_url", "Open a web address in the default browser.",
         _obj({"url": _STR}, ["url"])),
        ("open_file", "Open a file or folder with its default app. Use a full path.",
         _obj({"path": _STR}, ["path"])),
        ("get_clipboard", "Read the text that is on the Windows clipboard.", _obj({}, [])),
        ("set_clipboard", "Put text on the Windows clipboard.",
         _obj({"text": _STR}, ["text"])),
        ("take_screenshot", "Save a picture of the screen as a PNG file. Optional path is a full file name.",
         _obj({"path": _STR}, [])),
        ("list_monitors", "List the monitors (screens) of this PC with their size and position.", _obj({}, [])),
        ("list_windows", "List the open windows that have a title.", _obj({}, [])),
        ("focus_window", "Bring an open window to the front. Give part or all of its title.",
         _obj({"title": _STR}, ["title"])),
        ("close_window", "Close an open window. Give part or all of its title.",
         _obj({"title": _STR}, ["title"])),
        ("lock_screen", "Lock the Windows PC. Only use when the user asks for it.", _obj({}, [])),
        ("system_info", "Read basic PC info: local time, memory, C: drive space, battery and CPU cores.", _obj({}, [])),
        ("list_files", "List the files and folders in a folder. Default is the user's home folder.",
         _obj({"path": _STR}, [])),
        ("read_file", "Read the text of a file. Use a full path.",
         _obj({"path": _STR, "max_chars": _INT}, ["path"])),
        ("write_file", "Create or replace a text file. Use a full path. Parent folders are made for you.",
         _obj({"path": _STR, "content": _STR}, ["path", "content"])),
        ("replace_in_file", "Change part of a text file safely. find is the exact text to replace and replace is the new text. It fails when find is missing, or when find appears more than once and all is false. Set all to true to change every match.",
         _obj({"path": _STR, "find": _STR, "replace": _STR, "all": _BOOL}, ["path", "find", "replace"])),
        ("search_in_files", "Search inside text and code files in a folder for a word or piece of code. Returns file paths with line numbers. extensions like 'py,js' limits the search.",
         _obj({"folder": _STR, "query": _STR, "extensions": _STR, "limit": _INT}, ["folder", "query"])),
        ("project_overview", "Map a project folder: file counts, languages, key files, entry files, tests and top files. Start coding help with this.",
         _obj({"path": _STR}, ["path"])),
        ("test_project", "Check a project folder for the user: Python syntax, JavaScript and HTML script syntax, JSON, and run tests when test files exist. Reports OK or what failed. Use it after coding changes and on games.",
         _obj({"folder": _STR, "run_tests": _BOOL}, ["folder"])),
        ("game_design_doc", "Write a GAME_DESIGN.md for a game idea: the dream, genre, core loop, controls, levels, art plan, build checklist and playtest questions. Includes a suggested kind.",
         _obj({"title": _STR, "idea": _STR, "folder": _STR}, ["title", "idea"])),
        ("search_files", "Find files or folders by name inside a folder. pattern can use * and ?, like *.pdf. Default folder is the user's home folder.",
         _obj({"pattern": _STR, "path": _STR, "limit": _INT}, ["pattern"])),
        ("create_project", "Create a complete project folder from an idea. kind is auto, ai, python, web, node, automation, docs or game. It writes starter code plus README.md, PLAN.md, TASKS.md and AGENTS.md, makes data/docs/assets folders and saves it in Documents\\ClickerProjects\\<name> unless folder is given. Use this when the user asks to start a project, app, website, AI project or program.",
         _obj({"idea": _STR, "kind": {"type": "string", "enum": ["auto", "ai", "python", "web", "node", "automation", "docs", "game"]}, "title": _STR, "folder": _STR}, ["idea"])),
        ("make_folder", "Create a folder. Use a full path.",
         _obj({"path": _STR}, ["path"])),
        ("rename_file", "Rename a file or folder without moving it. Give the full path and the new name only (no slashes).",
         _obj({"path": _STR, "new_name": _STR}, ["path", "new_name"])),
        ("copy_file", "Copy a file or folder to a new path or into a folder.",
         _obj({"source": _STR, "destination": _STR}, ["source", "destination"])),
        ("move_file", "Move a file or folder to a new path or into a folder.",
         _obj({"source": _STR, "destination": _STR}, ["source", "destination"])),
        ("delete_file", "Delete a file, or an empty folder. This always asks the user first.",
         _obj({"path": _STR}, ["path"])),
        ("run_command", "Run a PowerShell command on this PC and get its output. Use it for builds, tests and small jobs. It asks the user first when asking is on.",
         _obj({"command": _STR, "cwd": _STR}, ["command"])),
        ("create_image", "Make a picture from a text prompt and save it as a file. Optional path can be a full file name. width and height are 256 to 1536. style picks an art style: " + style_list + ". Default is auto. Set open_after to true to show the picture right away. This is free and needs no key; there is no fixed daily limit.",
         _obj({"prompt": _STR, "path": _STR, "width": _INT, "height": _INT, "style": {"type": "string", "enum": artkit.style_names()}, "open_after": _BOOL}, ["prompt"])),
        ("make_game_art", "Draw a full set of game art offline with no internet and no limit: background, seamless tile, pixel sprites, coin, gem, star items and app icon. theme is words like neon, space, forest, ocean, candy, lava, ice, gold, robot or desert. style sets the background look and defaults to pixel_art; sprites and items are always pixel art. Optional accent color like #22d3ee, sprites 1 to 12, width and height.",
         _obj({"folder": _STR, "theme": _STR, "style": {"type": "string", "enum": artkit.style_names()}, "accent": _STR, "sprites": _INT, "width": _INT, "height": _INT}, ["folder"])),
        ("web_search", "Search the web for fresh facts, news or pages. Returns titles, links and short text. Use open_webpage to read a result.",
         _obj({"query": _STR}, ["query"])),
        ("open_webpage", "Open a web page and return its readable text and title. Use a full web address.",
         _obj({"url": _STR, "max_chars": _INT}, ["url"])),
        ("browser", "Control the user's real Chrome browser through the Clicker Chrome extension. Use this for the current tab, selected text, page text, clicking links or buttons, filling fields, pressing keys, scrolling, switching tabs, going back or forward, reloading, opening pages, finding text or selecting text on the page. action: 'status' checks the extension connection; 'tab' reads the current Chrome tab; 'read_page' reads page text; 'selection' reads selected text; 'tabs' lists open tabs; 'open_url' opens a web address in the current tab or a new tab (new_tab true); 'click' clicks an element by selector or by visible text; 'fill' types into a field by selector or by field label/placeholder and can submit with enter; 'press_key' sends a key to the page; 'scroll' scrolls up or down; 'back', 'forward' and 'reload' move the current tab; 'switch_tab' brings a tab forward by tab_id, title or url; 'close_tab' closes a tab; 'find' finds text on the page; 'select_text' selects matching text. The Chrome extension must be installed and Chrome must be open. If status says not connected, tell the user how to load the chrome_extension folder.",
         _obj({"action": {"type": "string", "enum": ["status", "tab", "read_page", "selection", "tabs", "open_url", "click", "fill", "press_key", "scroll", "back", "forward", "reload", "switch_tab", "close_tab", "find", "select_text"]}, "selector": _STR, "text": _STR, "field": _STR, "url": _STR, "new_tab": _BOOL, "submit": _BOOL, "key": _STR, "direction": _STR, "amount": _INT, "y": _INT, "tab_id": _INT, "title": _STR, "index": _INT, "max_chars": _INT, "timeout": _INT}, ["action"])),
        ("get_weather", "Get today's weather for a city: temperature, feels like, humidity, wind, rain chance and high and low. This is free and needs no key.",
         _obj({"city": _STR}, ["city"])),
        ("daily_briefing", "Make a short Jarvis-style daily briefing: date and time, weather if a city is given, PC status, pending reminders and tasks, smart home status and active workflows. Use when the user says good morning, asks to be briefed or wants a daily check-in. If the user wants weather and no city is known, ask for the city once.",
         _obj({"city": _STR, "name": _STR}, [])),
        ("notes", "Save and read the user's notes, information and missed calls. action: 'add' saves a note from text (optional kind: note or info); 'list' shows recent notes (optional query, kind, limit); 'search' finds notes by query; 'missed' lists missed calls with new ones marked (optional unseen true for only new ones); 'seen' marks missed calls as seen (optional ids list); 'delete' removes a note by id. Use this whenever the user says remember this, take a note, note this, log this, save this info, or asks what they missed or about missed calls.",
         _obj({"action": {"type": "string", "enum": ["add", "list", "search", "missed", "seen", "delete"]}, "text": _STR, "kind": _STR, "query": _STR, "id": _STR, "ids": {"type": "array", "items": _STR}, "unseen": _BOOL, "limit": _INT, "source": _STR}, ["action"])),
        ("schedule", "Manage the user's meetings, appointments and daily schedule. action: 'add' adds an event with title, start (local time like 2026-12-19 14:30), optional end, location and notes; 'list' lists events (optional day like 2026-12-19 or today, limit); 'today' shows today's meetings and events; 'delete' removes an event by id. Use this for meetings, appointments, classes, calls and plans with a date and time.",
         _obj({"action": {"type": "string", "enum": ["add", "list", "today", "delete"]}, "title": _STR, "start": _STR, "end": _STR, "location": _STR, "notes": _STR, "day": _STR, "id": _STR, "limit": _INT}, ["action"])),
        ("device_status", "Check the status of the user's devices. action: 'list' shows phones, tablets and computers that reported to Clicker, with online state, battery, charging and storage; 'pc' shows this computer's time, CPU cores, disk, memory and battery. Use when asked about battery, storage, what devices are connected, or status from the phone, tablet or computer.",
         _obj({"action": {"type": "string", "enum": ["list", "pc"]}}, ["action"])),
        ("home_assistant", "Control smart home devices through Home Assistant. Needs a Home Assistant URL and long-lived token saved in Panel > Home > Smart home (or HOME_ASSISTANT_URL and HOME_ASSISTANT_TOKEN). action: 'status' checks the connection; 'list' lists devices (optional domain like light, switch, climate, scene, script and optional query); 'state' shows one entity; 'on', 'off' or 'toggle' changes a light, switch, fan, input_boolean, automation, climate, media_player or cover; 'brightness' sets a light to 0-100 percent; 'temperature' sets a climate target in C; 'scene' or 'script' runs one; 'service' calls a Home Assistant domain and service with optional data. Give entity_id like light.kitchen. Locks are blocked for safety. Never claim a device changed unless the tool result confirms it.",
         _obj({"action": {"type": "string", "enum": ["status", "list", "state", "on", "off", "toggle", "brightness", "temperature", "scene", "script", "service"]}, "entity_id": _STR, "domain": _STR, "query": _STR, "service": _STR, "brightness": _NUM, "temperature": _NUM, "data": {"type": "object"}, "limit": _INT}, ["action"])),
        ("bluetooth_audio", "List paired Bluetooth devices, connect or disconnect paired Bluetooth headphones/speakers, control the Bluetooth radio, check for Bluetooth problems, or fix pairing and connection issues on this Windows PC. action: 'list' shows paired headphones/speakers and the default speaker/mic; 'connect' or 'disconnect' by name (optional when only one headset is paired); 'diagnose' checks Bluetooth services, radio state, adapter, Windows device errors and paired devices (read-only); 'repair' tries safe fixes: starts Bluetooth services, turns Bluetooth on or restarts the radio, restarts a problem adapter (needs administrator rights) and reconnects the named or only paired headset, then checks the result; 'radio' with state on, off or toggle turns Bluetooth on or off; 'forget' removes the pairing for name so it can be paired cleanly again (only when the user asks to unpair or remove it); 'settings' or 'pair' opens Windows Bluetooth settings with pairing steps. name is the device name or part of it (for example V60044BT or AirPods). Pairing a brand-new device needs the user to click Add device and approve the code or PIN on screen; Clicker cannot enter the PIN or silently pair a new device. Clicker talks and listens through the default Windows speaker and microphone, so pick the headphones as the default audio device to hear Clicker through them. Never claim a device is connected or fixed unless the tool result says so.",
         _obj({"action": {"type": "string", "enum": ["list", "connect", "disconnect", "diagnose", "repair", "radio", "forget", "settings", "pair"]}, "name": _STR, "state": {"type": "string", "enum": ["on", "off", "toggle"]}}, ["action"])),
        ("add_reminder", "Add a reminder for the user. due is local time like 2026-12-19 15:00. repeat is none, daily, weekdays, weekly, hourly, or like 'every 30 minutes'.",
         _obj({"text": _STR, "due": _STR, "repeat": _STR}, ["text", "due"])),
        ("add_routine", "Schedule a task that Clicker does by itself like Google Gemini tasks: a one-time or repeating prompt. prompt is full instructions for the future run, like 'Read my unread Gmail for ada@gmail.com, summarize what needs a reply and draft answers'. due is local time like 2026-12-19 08:00. repeat is none, daily, weekdays, weekly, hourly, or like 'every 30 minutes'. The task can use all tools (Gmail, files, web, weather, code, art).",
         _obj({"prompt": _STR, "due": _STR, "repeat": _STR, "text": _STR}, ["prompt", "due"])),
        ("list_reminders", "List the reminders and scheduled tasks that are not done yet, with run count and the latest result for tasks.", _obj({}, [])),
        ("run_task", "Run a scheduled task right now, without waiting for its next time. Give its id from list_reminders. Clicker starts it after this answer, or queues it if busy.",
         _obj({"id": _STR}, ["id"])),
        ("mission", "Start or manage a self-running mission: a big goal Clicker works on by itself, round after round, with all its tools, until it finishes, needs the user, or is stopped. action 'start' with goal saves it and starts it after this answer; 'list' shows missions; 'status' shows one (optional id); 'pause' pauses the active mission; 'resume' resumes a paused mission (optional id); 'stop' stops one. Missions are saved across restarts and still use normal safety checks and provider limits.",
         _obj({"action": {"type": "string", "enum": ["start", "list", "status", "pause", "resume", "stop"]}, "goal": _STR, "id": _STR}, ["action"])),
        ("workflow", "Start and manage multiple saved workflows: separate jobs that stay active together and work in turns from the PC or the phone. action 'start' with goal saves a new workflow and starts it (optional name, repo like owner/name or a GitHub link, folder path for the project); 'list' shows all workflows with status dots and rounds; 'status' shows one (optional id); 'pause' pauses the current or named workflow; 'resume' (or 'run') continues a paused or stopped workflow; 'stop' stops one; 'delete' removes one by id. Several workflows can be active at once: Clicker works them in turns, one round each, because it has one worker. Unlike a one-time mission, workflows are saved for later and can each work on their own GitHub repo or folder. They still use normal safety checks and provider limits. Pair this with GitHub tools to work on different repos from your phone or computer.",
         _obj({"action": {"type": "string", "enum": ["start", "list", "status", "pause", "resume", "stop", "delete"]}, "goal": _STR, "name": _STR, "repo": _STR, "folder": _STR, "id": _STR}, ["action"])),
        ("get_task_result", "Read the full saved result of a scheduled task's last run. Give its id from list_reminders.",
         _obj({"id": _STR}, ["id"])),
        ("complete_reminder", "Mark a reminder or task as done. Give its id from list_reminders.",
         _obj({"id": _STR}, ["id"])),
        ("delete_reminder", "Delete a reminder or task. Give its id from list_reminders.",
         _obj({"id": _STR}, ["id"])),
        ("remember", "Save a fact about the user that is worth remembering later, like their name or what they are working on.",
         _obj({"text": _STR}, ["text"])),
        ("recall", "Read back saved facts. Optional query filters them.",
         _obj({"query": _STR}, [])),
        ("forget", "Forget a saved fact. Give the text of the fact.",
         _obj({"text": _STR}, ["text"])),
        ("save_skill", "Save a workflow as a named skill that you can follow again later. steps is a short list of clear steps.",
         _obj({"name": _STR, "steps": _STR}, ["name", "steps"])),
        ("list_skills", "List the saved skills.", _obj({}, [])),
        ("get_skill", "Read the full steps of a saved skill. Give its name.",
         _obj({"name": _STR}, ["name"])),
        ("delete_skill", "Delete a saved skill. Give its name.",
         _obj({"name": _STR}, ["name"])),
        ("make_game", "Build a complete playable game in a folder, ready for PC and phone browsers. kind is platformer, shooter, 3d_collect, breakout, runner, memory, retro or racer. Optional title and accent color like #3b82f6. Edit levels.js to change levels.",
         _obj({"kind": {"type": "string", "enum": ["platformer", "shooter", "3d_collect", "breakout", "runner", "memory", "retro", "racer"]}, "folder": _STR, "title": _STR, "accent": _STR}, ["kind", "folder"])),
        ("make_game_from_idea", "Build a complete playable game straight from the user's idea in their own words. Picks the best kind (platformer, shooter, 3d_collect, breakout, runner, memory, retro or racer), then writes index.html, levels.js and README.txt in a folder, ready for PC and phone. Optional folder, title and accent color like #3b82f6.",
         _obj({"idea": _STR, "folder": _STR, "title": _STR, "accent": _STR}, ["idea"])),
        ("add_game_level", "Add one new, slightly harder level to an existing Clicker game folder by editing levels.js. kind is optional and is guessed from the game when left out. idea or name can theme the new level.",
         _obj({"folder": _STR, "kind": {"type": "string", "enum": ["platformer", "shooter", "3d_collect", "breakout", "runner", "memory", "retro", "racer"]}, "idea": _STR, "name": _STR}, ["folder"])),
        ("remake_game", "Remake any game in the user's Documents\\ClickerGames library as the user's own new game. source is a game folder name or part of a game title from list_games. title is the user's own new title (optional) and idea is their twist or new idea (optional). Clicker builds a fresh original game of the same kind in a new folder with new levels, fresh code and the user's own image files copied over. Never copy logos, music, characters or assets from commercial games; make an original game inspired by the idea.",
         _obj({"source": _STR, "title": _STR, "idea": _STR}, ["source"])),
        ("make_design", "Make a polished art or design page in a folder. kind is poster, card, landing or logo. title, subtitle, accent color like #3b82f6, and text (extra lines, one per line) shape the look. logo also writes logo.svg. Opens in the browser.",
         _obj({"kind": {"type": "string", "enum": ["poster", "card", "landing", "logo"]}, "folder": _STR, "title": _STR, "subtitle": _STR, "accent": _STR, "text": _STR, "open_after": _BOOL}, ["kind", "folder"])),
        ("create_3d_model", "Make a 3D model as an OBJ file with colors, plus a browser preview page. shape is cube, sphere, cylinder, cone, pyramid, torus, capsule, coin, house, tree, robot or sword. size is in meters. Set open_after to true to show the preview.",
         _obj({"shape": {"type": "string", "enum": ["cube", "sphere", "cylinder", "cone", "pyramid", "torus", "capsule", "coin", "house", "tree", "robot", "sword"]}, "path": _STR, "size": _NUM, "height": _NUM, "color": _STR, "open_after": _BOOL}, ["shape"])),
        ("image_to_3d", "Make a 3D model from a picture file: turns the picture into a colored 3D relief (height comes from brightness) and saves an OBJ file, MTL colors and a browser preview. image is the picture path. width is in meters, height is how deep the relief is, grid is the detail level 8 to 96. Set open_after to true to show the preview.",
         _obj({"image": _STR, "path": _STR, "width": _NUM, "height": _NUM, "grid": _INT, "color": _STR, "open_after": _BOOL}, ["image"])),
        ("annotate_screen", "Draw Skydive-style graphics over the screen so the user can watch and learn: circles, boxes, arrows, lines and short notes. marks is a list (max 12). Each mark is an object: {type:'circle', x, y, label, radius?}; {type:'box', x1, y1, x2, y2, label}; {type:'arrow', x1, y1, x2, y2, label}; {type:'line', x1, y1, x2, y2}; {type:'text', x, y, text}. x and y use the 0 to 1000 screen scale. Optional color: blue, green, red, amber, violet or white.",
         _obj({"marks": {"type": "array", "items": {"type": "object", "properties": {"type": _STR, "x": _NUM, "y": _NUM, "x1": _NUM, "y1": _NUM, "x2": _NUM, "y2": _NUM, "label": _STR, "text": _STR, "radius": _NUM, "color": _STR}}}}, ["marks"])),
        ("zip_folder", "Zip a folder so it can be sent to any PC or phone. Optional zip_path. Returns the zip file path.",
         _obj({"folder": _STR, "zip_path": _STR}, ["folder"])),
        ("share_folder", "Share a folder over the local network so a phone on the same Wi-Fi or another PC can open it in a browser (games, art, 3D previews). It also gives a zip download link and a QR code. port defaults to 8000, lan defaults to true, open_browser defaults to true.",
         _obj({"folder": _STR, "port": _INT, "lan": _BOOL, "open_browser": _BOOL}, ["folder"])),
        ("stop_share", "Stop share links made by share_folder. Optional folder stops only that one.",
         _obj({"folder": _STR}, [])),
        ("show_numbers", "Number every clickable control (buttons, links, fields) on the active window and draw the numbers on screen. Returns the numbered list with positions. Use it when the user does not know what to click.",
         _obj({}, [])),
        ("click_number", "Click the control with a number from the last show_numbers list.",
         _obj({"number": _INT}, ["number"])),
        ("phone_assistant", "Organize and control the user's Android phone through the Clicker Android app while it is open and connected to this PC. action: 'status' (phone control permissions), 'stats' (battery, storage, app count, model), 'list_apps' (installed app names and packages), 'open_app' (app is a name or package), 'app_info' (opens Android app info to clear cache/data or uninstall; app is a name or package), 'uninstall' (app; opens the Android confirm screen, user must confirm), 'open_settings' (panel: settings, wifi, bluetooth, data, storage, battery, apps, sound, display, notifications, location, security, accessibility), 'read_screen' (visible screen text and controls as JSON), 'tap' (x,y screen coordinates), 'swipe' (x1,y1,x2,y2, optional ms), 'back', 'home', 'recents', 'notifications', 'quick_settings', 'call' (target: a contact name, a phone number, or 'me' to call the saved My phone number; places a real phone call and asks for Phone and Contacts permission the first time). Use it when the user asks to organize, clean up, check, control or call from their phone. It works only while the Clicker Android app is open on the phone; Chrome cannot control other apps. Android asks the user to confirm uninstall, some apps block accessibility, and Clicker cannot make payments, bypass locks or bypass Android permissions.",
         _obj({"action": {"type": "string", "enum": ["status", "stats", "list_apps", "open_app", "app_info", "uninstall", "open_settings", "read_screen", "tap", "swipe", "back", "home", "recents", "notifications", "quick_settings", "call"]}, "app": _STR, "name": _STR, "target": _STR, "panel": _STR, "x": _INT, "y": _INT, "x1": _INT, "y1": _INT, "x2": _INT, "y2": _INT, "ms": _INT, "timeout": _INT}, ["action"])),
        ("github_repo", "Work with GitHub directly using git on this PC. action 'status' shows the GitHub login, git name, and a folder's branch, remote and changed files (no changes). action 'create' creates a new GitHub repo (repo is a name like my-game or owner/my-game; visibility private or public, default private) and pushes the folder. action 'update' commits local changes and pushes the current branch to an existing repo (repo link, owner/name, or leave empty to use origin). action 'publish' publishes a web project folder to a public GitHub repo with GitHub Pages, adds phone install files (manifest, service worker, icons, Install button) when missing, and gives a link to install the project on a phone from anywhere. It asks the user to confirm first, blocks private files like .env, never force pushes, checks the pushed commit, and says plainly when login or permission is needed.",
         _obj({"action": {"type": "string", "enum": ["status", "create", "update", "publish"]}, "folder": _STR, "repo": _STR, "visibility": {"type": "string", "enum": ["private", "public"]}, "message": _STR, "description": _STR, "branch": _STR, "title": _STR}, ["action"])),
        ("get_repo", "Download a public GitHub repo by link into Documents/ClickerProjects so you can read, re-engineer and improve it. Optional folder and branch.",
         _obj({"url": _STR, "folder": _STR, "branch": _STR}, ["url"])),
        ("export_game", "Package a game folder for a target: web (zip for any browser), mobile (manifest, icon, phone readme and zip), pc (Play on PC.bat and zip) or console (PORTING_GUIDE.md with steps for consoles and retro machines).",
         _obj({"folder": _STR, "target": {"type": "string", "enum": ["web", "mobile", "pc", "console"]}, "accent": _STR}, ["folder"])),
        ("streamer_coach", "Remember who the user is as a streamer and coach them honestly. action 'save' stores profile fields (name, platform, handle, followers, avg_viewers, games, schedule, setup, goals, hours); 'review' gives who they are, the honest truth about their popularity, fixes and a 7-day plan; 'quality' gives OBS, bitrate, mic, camera and overlay tips; 'setup' gives a free step-by-step guide for OBS, Twitch, YouTube, multi-stream and stopping background music on stream; 'ideas' gives content ideas.",
         _obj({"action": {"type": "string", "enum": ["save", "review", "quality", "setup", "ideas"]}, "name": _STR, "platform": _STR, "handle": _STR, "followers": _STR, "avg_viewers": _STR, "games": _STR, "schedule": _STR, "setup": _STR, "goals": _STR, "hours": _STR}, ["action"])),
        ("edit_image", "Edit an image file that already exists on the PC: resize, square (center crop for profile or thumbnail), crop, rotate, blur, sharpen, grayscale, sepia, round (rounded corners) or caption (add a text bar). Saves a new PNG or JPG and returns the path. Use open_file to show it.",
         _obj({"image_path": _STR, "output_path": _STR, "action": {"type": "string", "enum": ["resize", "square", "crop", "rotate", "blur", "sharpen", "grayscale", "sepia", "round", "caption"]}, "width": _INT, "height": _INT, "x": _INT, "y": _INT, "crop_w": _INT, "crop_h": _INT, "angle": _NUM, "radius": _INT, "text": _STR, "blur_radius": _INT}, ["image_path"])),
        ("find_tutorials", "Find real tutorial videos and guides for any topic: cooking, streaming, coding, crafts, AI tools, a project, anything. kind 'video' searches YouTube, 'tiktok' searches TikTok, 'article' searches written guides, 'free' searches free courses and tools. Returns titles and links. Use open_webpage on a link to read the steps, then explain them in simple words.",
         _obj({"topic": _STR, "kind": {"type": "string", "enum": ["video", "tiktok", "article", "free"]}, "limit": _INT}, ["topic"])),
        ("accounts", "Connect and manage ALL of the user's accounts with no limit from a catalog of 100+ apps and services (Gmail, Google, YouTube, Twitch, TikTok, Instagram, X, Discord, GitHub, Outlook, Notion, Slack, Teams, Drive, Figma, Steam, banking and more). You can add several accounts for the same app and label them Work, Personal or anything else. action 'add' saves an account (service, email, label, password or Gmail app password, notes); 'list' shows every connected account (never passwords); 'update' changes notes, label or password; 'remove' forgets one; 'open' opens the service sign-in page in the browser; 'apps' lists the catalog count and examples; 'help' explains how to make a free Gmail app password. Passwords are encrypted on the PC. Never print a password in chat.",
         _obj({"action": {"type": "string", "enum": ["add", "list", "update", "remove", "open", "apps", "help"]}, "service": _STR, "email": _STR, "label": _STR, "password": _STR, "notes": _STR, "query": _STR, "imap_host": _STR, "smtp_host": _STR}, ["action"])),
        ("gmail", "Work with any connected Gmail account using its app password. action 'inbox' lists newest mail (optional unread_only, text, limit); 'search' finds mail by words; 'read' reads one message by uid; 'send' sends or replies to email (account, to, subject, body, cc); 'help' explains Gmail app passwords. You may add as many Gmail accounts as the user has. Always read back a draft and get the user's OK before sending or deleting.",
         _obj({"action": {"type": "string", "enum": ["inbox", "search", "read", "send", "help"]}, "account": _STR, "uid": _STR, "text": _STR, "limit": _INT, "unread_only": _BOOL, "to": _STR, "subject": _STR, "body": _STR, "cc": _STR}, ["action"])),
        ("timer", "Set, list or cancel a timer or Pomodoro like Alexa-style Jarvis assistants. action 'start' with minutes and/or seconds (or duration like '10 minutes'), optional label; 'pomodoro' starts a 25-minute focus timer (optional minutes); 'list' shows active timers with time left; 'cancel' removes one by id. Timers alert the user with sound and text when they finish while Clicker is open.",
         _obj({"action": {"type": "string", "enum": ["start", "pomodoro", "list", "cancel"]}, "minutes": _NUM, "seconds": _NUM, "duration": _STR, "label": _STR, "id": _STR}, ["action"])),
        ("get_news", "Get current news headlines from free RSS feeds with no key. Optional topic or query (for example 'AI', 'Formula 1' or 'local news'), optional category like world, tech, science, business, health or sports, and limit (default 6). Returns titles, sources, times and links. Use open_webpage on a link to read the full story.",
         _obj({"topic": _STR, "query": _STR, "category": _STR, "limit": _INT}, [])),
        ("media", "Control music and media on the PC and open music searches. action 'play_music' with query and optional service (youtube, spotify, soundcloud) opens a search in the browser; 'play_pause', 'next', 'previous', 'mute', 'volume_up' and 'volume_down' send media keys. Use this when the user asks to play a song, pause music, skip a track, mute or change volume.",
         _obj({"action": {"type": "string", "enum": ["play_music", "play_pause", "next", "previous", "mute", "volume_up", "volume_down"]}, "query": _STR, "song": _STR, "service": {"type": "string", "enum": ["youtube", "spotify", "soundcloud"]}}, ["action"])),
        ("knowledge", "Local document knowledge base (RAG): learn documents and search them with sources. action 'add_file' learns a text file by path (optional title); 'add_text' saves text with optional title and source; 'search' finds matching passages by query (optional limit); 'list' shows learned documents; 'delete' removes one by id or title; 'clear' removes all; 'stats' shows counts. Use this when the user asks to learn, read and remember a document, or asks questions about their files and notes.",
         _obj({"action": {"type": "string", "enum": ["add_file", "add_text", "search", "list", "delete", "clear", "stats"]}, "path": _STR, "text": _STR, "title": _STR, "source": _STR, "query": _STR, "id": _STR, "limit": _INT}, ["action"])),
        ("deep_research", "Do a deep research report on a topic: runs several web searches, opens the best pages, saves a Markdown report with all links and source text, and returns the report path. topic is the subject; depth 1 to 3 controls how many searches and pages are used (default 2). Use this when the user asks for deep research, a thorough report, a comparison with sources, or a cited overview.",
         _obj({"topic": _STR, "query": _STR, "depth": _INT}, ["topic"])),
        ("local_ai", "Manage local Ollama AI models for offline free Jarvis use. action 'status' checks if Ollama is running and shows installed and loaded models; 'models' lists installed models; 'pull' with model downloads a model like qwen2.5vl:7b or qwen2.5:7b (can take several minutes); 'recommend' lists good free models. Use this when the user asks about offline AI, local models, Ollama, or needs to download a model.",
         _obj({"action": {"type": "string", "enum": ["status", "models", "pull", "recommend"]}, "model": _STR, "name": _STR}, ["action"])),
        ("mcp", "Connect Clicker to MCP (Model Context Protocol) servers to use tools from other open-source Jarvis and AI projects. action 'list_servers' shows saved servers; 'add_server' saves one with name, command and cmd_args (list of arguments); 'remove_server' with name; 'tools' with optional server lists the tools a server offers; 'call' with server, tool and params (JSON object) runs one tool and returns its text; 'status' tests saved servers. Only servers saved by the user can run.",
         _obj({"action": {"type": "string", "enum": ["list_servers", "add_server", "remove_server", "tools", "call", "status"]}, "server": _STR, "name": _STR, "command": _STR, "cmd_args": {"type": "array", "items": _STR}, "env": {"type": "object"}, "tool": _STR, "params": {"type": "object"}}, ["action"])),
        ("computer_mode", "Show or switch Clicker's Skydive/Freefall-style action mode and speed. action 'get' or 'status' shows the mode and speed; 'set' with mode drive (real mouse and keyboard), guide (explain and point, never click or type), dry_run (plan each step and never act) or background (use Windows accessibility to click or type without moving the pointer); 'speed' with deliberate, balanced or fast controls click and typing speed; 'reset' returns to drive and balanced. Use this when the user asks for guide mode, dry-run, background mode, drive mode, action speed, or asks what mode Clicker is in.",
         _obj({"action": {"type": "string", "enum": ["get", "status", "set", "speed", "reset"]}, "mode": {"type": "string", "enum": ["drive", "guide", "dry_run", "background"]}, "speed": {"type": "string", "enum": ["deliberate", "balanced", "fast"]}}, ["action"])),
        ("agents", "Manage named Jarvis agents (like HeyClicky Clickys). Each agent has its own instructions, role, memory, chat history and folder. action 'create' with name, optional instructions, role and color; 'list'; 'get' with name; 'update' with name and new_name, instructions, role or color; 'delete' with name; 'remember' with name and text; 'recall' with name and optional query; 'log' with name, question and answer; 'history' with name; 'write_file' with name, filename and content; 'files' with name. Use this when the user asks to create a named agent, asks an agent to remember something, or wants separate long-lived helpers like a research agent, coding agent or writing agent.",
         _obj({"action": {"type": "string", "enum": ["create", "list", "get", "update", "delete", "remember", "recall", "log", "history", "write_file", "files"]}, "name": _STR, "new_name": _STR, "role": _STR, "color": _STR, "instructions": _STR, "text": _STR, "query": _STR, "id": _STR, "question": _STR, "answer": _STR, "filename": _STR, "content": _STR}, ["action"])),
        ("suggestions", "Show proactive suggestions for what Clicker can take off the user's plate, like HeyClicky. Suggestions come from today's schedule, reminders, unseen missed calls and recent notes. action 'list' shows suggestions with ids, time and plans; 'do' with id starts one now; 'adjust' with id and change edits its plan before running; 'dismiss' with id hides one; 'reset' clears dismissed and accepted suggestions. Use this when the user asks what they should do, what can you take off my plate, for suggestions or for a morning check-in.",
         _obj({"action": {"type": "string", "enum": ["list", "do", "adjust", "dismiss", "reset"]}, "id": _STR, "change": _STR, "text": _STR, "limit": _INT}, ["action"])),
    ]
    tools = []
    for name, description, params in specs:
        tools.append({
            "type": "function",
            "function": {"name": name, "description": description, "parameters": params},
        })
    return tools


def _resolve(path):
    raw = str(path or "").strip() or "~"
    p = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not p.is_absolute():
        p = Path.home() / p
    return p


def _point(args):
    vx, vy, vw, vh = virtual_screen()
    x = float(args.get("x", 500))
    y = float(args.get("y", 500))
    return to_screen(x, y, (vx, vy, vw, vh))


def _image(url, timeout=150):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Clicker)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError("The image service returned error %d." % exc.code)
    except urllib.error.URLError as exc:
        raise RuntimeError("Cannot reach the image service. Check the internet. (%s)" % exc.reason)
    except TimeoutError:
        raise RuntimeError("The image service took too long.")
    return data


def create_image(prompt, path=None, width=1024, height=1024, cfg=None, open_after=True, style=None):
    """Make an image with the free Pollinations service and save it."""
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("The image prompt is empty.")
    style_words = artkit.style_prompt(style)
    if style_words:
        prompt = prompt.rstrip(" .,") + ", " + style_words
    try:
        width = int(width)
        height = int(height)
    except (TypeError, ValueError):
        width, height = 1024, 1024
    width = max(256, min(1536, width))
    height = max(256, min(1536, height))
    endpoint = ((cfg or {}).get("image_endpoint") or DEFAULT_IMAGE_ENDPOINT).strip().rstrip("/")
    query = urllib.parse.urlencode({
        "width": width, "height": height, "nologo": "true", "seed": random.randint(1, 999999),
    })
    url = "%s/%s?%s" % (endpoint, urllib.parse.quote(prompt, safe=""), query)
    try:
        data = _image(url)
    except RuntimeError as exc:
        raise RuntimeError(str(exc) + " Try create_image again in a moment, or use make_game_art to draw game art offline with no limit.")
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        default_ext = ".png"
    elif data[:2] == b"\xff\xd8":
        default_ext = ".jpg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        default_ext = ".webp"
    else:
        raise RuntimeError("The image service did not send back an image.")
    if path:
        target = _resolve(path)
        if not target.suffix or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            target = target.with_suffix(default_ext)
    else:
        folder = Path(output_dir("pictures", cfg))
        target = folder / ("clicker_%s%s" % (time.strftime("%Y%m%d_%H%M%S"), default_ext))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    opened = False
    if open_after:
        try:
            os.startfile(str(target))
            opened = True
        except Exception:
            opened = False
    note = " I opened it for the user." if opened else " Call open_file to show it to the user."
    return "Saved the image to %s (%d x %d).%s" % (target, width, height, note)


# --- web helpers -------------------------------------------------------

def _fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.geturl(), resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError("The web server returned error %d." % exc.code)
    except urllib.error.URLError as exc:
        raise RuntimeError("Cannot reach the web. Check the internet. (%s)" % exc.reason)
    except TimeoutError:
        raise RuntimeError("The web page took too long to load.")


def _strip_html(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _decode_search_link(href):
    href = html.unescape(href or "").strip()
    if "uddg=" in href:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        if query.get("uddg"):
            return query["uddg"][0]
    if "/ck/a" in href or "bing.com/ck/" in href:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        value = (query.get("u") or [""])[0]
        if value.startswith("a1"):
            raw = value[2:]
            raw += "=" * (-len(raw) % 4)
            try:
                return base64.urlsafe_b64decode(raw).decode("utf-8", "replace")
            except Exception:
                pass
    if href.startswith("//"):
        href = "https:" + href
    return href


def _parse_bing(text, limit):
    results = []
    parts = re.split(r'<li class="b_algo"', text, flags=re.I)[1:]
    for part in parts:
        match = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', part, re.S | re.I)
        if not match:
            continue
        link = _decode_search_link(match.group(1))
        title = _strip_html(match.group(2))
        snippet_match = re.search(r"<p[^>]*>(.*?)</p>", part, re.S | re.I)
        snippet = _strip_html(snippet_match.group(1)) if snippet_match else ""
        if title and link.startswith("http"):
            results.append((title, link, snippet))
        if len(results) >= limit:
            break
    return results


def _instant_answer(query):
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode({
        "q": query, "format": "json", "no_html": "1", "skip_disambig": "1",
    })
    _final, _ctype, raw = _fetch(url, timeout=20)
    data = json.loads(raw.decode("utf-8", "replace"))
    lines = []
    abstract = (data.get("AbstractText") or data.get("Answer") or "").strip()
    if abstract:
        lines.append(abstract)
        if data.get("AbstractURL"):
            lines.append("Source: " + data["AbstractURL"])
    for item in data.get("RelatedTopics", []):
        if isinstance(item, dict):
            if item.get("Topics"):
                for sub in item["Topics"][:4]:
                    if isinstance(sub, dict) and sub.get("Text"):
                        lines.append("- %s (%s)" % (sub["Text"][:220], sub.get("FirstURL", "")))
            elif item.get("Text"):
                lines.append("- %s (%s)" % (item["Text"][:220], item.get("FirstURL", "")))
        if len(lines) >= 8:
            break
    if not lines:
        return "No web results were found for: " + query
    return "Short answer for %s:\n%s" % (query, "\n".join(lines))


def web_search(query, cfg=None, limit=6):
    query = str(query or "").strip()
    if not query:
        raise ValueError("The search text is empty.")
    endpoint = ((cfg or {}).get("search_endpoint") or "https://www.bing.com/search").strip()
    sep = "&" if "?" in endpoint else "?"
    url = "%s%sq=%s" % (endpoint, sep, urllib.parse.quote_plus(query))
    results = []
    try:
        _final, _ctype, raw = _fetch(url, timeout=25)
        results = _parse_bing(raw.decode("utf-8", "replace"), limit)
    except Exception:
        results = []
    if results:
        lines = []
        for index, (title, link, snippet) in enumerate(results[:limit], 1):
            lines.append("%d. %s\n   %s\n   %s" % (index, title[:140], link, snippet[:260]))
        return "Web results for: %s\n%s" % (query, "\n".join(lines))
    try:
        return _instant_answer(query)
    except Exception as exc:
        return "The web search did not work: %s" % exc


def find_tutorials(topic, kind="video", cfg=None, limit=5):
    """Find real tutorial videos, TikTok clips, guides or free courses for a topic."""
    topic = str(topic or "").strip()
    if not topic:
        raise ValueError("Give a topic to find tutorials for.")
    kind = str(kind or "video").strip().lower()
    suffixes = {
        "video": "tutorial how to site:youtube.com",
        "tiktok": "site:tiktok.com",
        "article": "how to guide tutorial",
        "free": "free tutorial course for beginners",
    }
    query = "%s %s" % (topic, suffixes.get(kind, suffixes["video"]))
    try:
        lim = max(1, min(8, int(limit or 5)))
    except Exception:
        lim = 5
    out = web_search(query, cfg=cfg, limit=lim)
    return ("Tutorial search for: %s\n%s\nTip: call open_webpage on the best link to read it, then explain the steps in simple words."
            % (topic, out))


def open_webpage(url, max_chars=6000):
    raw_url = str(url or "").strip()
    if not raw_url:
        raise ValueError("No web address was given.")
    if "://" not in raw_url:
        raw_url = "https://" + raw_url
    final, ctype, raw = _fetch(raw_url, timeout=30)
    if ctype and any(word in ctype.lower() for word in ("image/", "video/", "audio/", "pdf", "octet-stream")):
        return "That link is a %s file, not a web page. URL: %s" % (ctype.split(";")[0], final)
    charset = "utf-8"
    match = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    if match:
        charset = match.group(1)
    text = raw.decode(charset, "replace")
    title_match = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    title = _strip_html(title_match.group(1)) if title_match else ""
    body = re.sub(r"<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    body = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</h[1-6]>|</tr>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html.unescape(body)
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n", body).strip()
    if not body:
        body = "(the page has no readable text)"
    try:
        max_chars = int(max_chars)
    except (TypeError, ValueError):
        max_chars = 6000
    max_chars = max(500, min(20000, max_chars))
    cut = len(body) > max_chars
    body = body[:max_chars] + ("\n... (page text cut)" if cut else "")
    return "Title: %s\nURL: %s\n\n%s" % (title or "(no title)", final, body)


def browser_control(args, cfg=None, hooks=None):
    """Use the Chrome extension to read or control the user's Chrome browser."""
    args = args or {}
    raw_action = str(args.get("action") or "status").strip().lower()
    action = raw_action
    action = {"current_tab": "tab", "selected_text": "selection", "page_text": "read_page",
              "navigate": "open_url", "type": "fill", "type_text": "fill", "click_text": "click",
              "press": "press_key", "scroll_up": "scroll", "scroll_down": "scroll",
              "new_tab": "open_url", "close": "close_tab", "back_page": "back",
              "forward_page": "forward", "reload_page": "reload", "go_back": "back",
              "go_forward": "forward", "list_tabs": "tabs"}.get(action, action)
    app = getattr(hooks, "app", None) if hooks is not None else None
    bridge = getattr(app, "bridge", None) if app is not None else None
    if bridge is None or not hasattr(bridge, "extension_status"):
        return ("The Clicker local bridge is not running. Start Clicker and keep it open, then load the "
                "chrome_extension folder in Chrome.")
    status = bridge.extension_status()
    if action in ("status", "connect", "connected"):
        if status.get("connected"):
            extra = " Last tab: %s" % status.get("title") if status.get("title") else ""
            return "Chrome extension is connected to Clicker." + extra
        return ("Chrome extension is not connected. In Chrome open chrome://extensions, turn on Developer mode, "
                "click Load unpacked and pick the chrome_extension folder. Keep Chrome open and click the "
                "Clicker extension icon once.")
    if action not in ("tab", "read_page", "selection", "tabs", "open_url", "click", "fill", "press_key",
                      "scroll", "back", "forward", "reload", "switch_tab", "close_tab", "find", "select_text"):
        return ("Unknown browser action '%s'. Use status, tab, read_page, selection, tabs, open_url, click, fill, "
                "press_key, scroll, back, forward, reload, switch_tab, close_tab, find or select_text." % action)
    if not status.get("connected"):
        latest = getattr(bridge, "latest_context", {}) or {}
        if action in ("tab", "selection") and latest and (latest.get("title") or latest.get("text")):
            title = latest.get("title") or "Chrome tab"
            if action == "selection":
                return "Saved selected text from Chrome: %s\n%s" % (title, latest.get("selection") or "(no selected text)")
            return "Saved Chrome tab: %s\n%s\n\n%s" % (title, latest.get("url") or "",
                                                              str(latest.get("text") or "")[:6000])
        return ("Chrome extension is not connected, so Clicker cannot control the browser. Ask the user to load the "
                "chrome_extension folder in Chrome with Load unpacked and keep Chrome open.")
    cmd_action = {"tab": "get_page", "read_page": "get_page", "selection": "get_page",
                  "tabs": "list_tabs"}.get(action, action)
    params = {}
    for key in ("selector", "text", "field", "url", "key", "direction", "title", "query"):
        if args.get(key) is not None:
            params[key] = args.get(key)
    for key in ("new_tab", "submit"):
        if args.get(key) is not None:
            params[key] = bool(args.get(key))
    for key in ("amount", "y", "tab_id", "index", "max_chars"):
        if args.get(key) is not None:
            try:
                params[key] = int(args.get(key))
            except (TypeError, ValueError):
                pass
    if raw_action == "new_tab" and "url" in params:
        params["new_tab"] = True
    if raw_action == "scroll_up" and not params.get("direction"):
        params["direction"] = "up"
    if raw_action == "scroll_down" and not params.get("direction"):
        params["direction"] = "down"
    try:
        timeout = int(args.get("timeout") or 20)
    except (TypeError, ValueError):
        timeout = 20
    timeout = max(3, min(60, timeout))
    res = bridge.browser_command(cmd_action, params, timeout=timeout)
    if not res.get("ok"):
        return "Chrome error: " + str(res.get("error") or "The Chrome extension could not do that.")
    result = res.get("result") if isinstance(res.get("result"), dict) else {}
    if cmd_action == "get_page":
        title = str(result.get("title") or "(no title)")
        url = str(result.get("url") or "")
        selection = str(result.get("selection") or "")
        text = str(result.get("text") or "")
        if action == "selection":
            return ("Selected text on %s (%s):\n%s" % (title, url, selection or "(no text is selected)"))
        try:
            max_chars = max(500, min(20000, int(args.get("max_chars") or 6000)))
        except (TypeError, ValueError):
            max_chars = 6000
        cut = len(text) > max_chars
        body = text[:max_chars] + ("\n... (page text cut)" if cut else "")
        lines = ["Chrome tab: %s" % title, "URL: %s" % url]
        if selection:
            lines.append("Selected text: %s" % selection[:2000])
        lines.append("Page text:\n" + (body or "(no readable text on the page)"))
        return "\n".join(lines)
    if cmd_action == "list_tabs":
        tabs = result.get("tabs") if isinstance(result.get("tabs"), list) else []
        if not tabs:
            return "No Chrome tabs were returned."
        rows = []
        for tab in tabs[:40]:
            mark = "*" if tab.get("active") else "-"
            rows.append("%s [%s] %s - %s" % (mark, tab.get("id", ""), tab.get("title", "(no title)"),
                                            tab.get("url", "")))
        return "Chrome tabs (* is active):\n" + "\n".join(rows)
    return str(result.get("message") or "Done.")


def get_weather(city, cfg=None):
    """Today's weather from Open-Meteo (free, no key)."""
    city = str(city or "").strip()
    if not city:
        raise ValueError("Say which city you want the weather for.")
    cfg = cfg or {}
    geo_endpoint = (cfg.get("weather_geo_endpoint") or "https://geocoding-api.open-meteo.com/v1/search").strip()
    api_endpoint = (cfg.get("weather_api_endpoint") or "https://api.open-meteo.com/v1/forecast").strip()
    geo_url = "%s?%s" % (geo_endpoint, urllib.parse.urlencode({
        "name": city, "count": 1, "language": "en", "format": "json",
    }))
    _final, _ctype, raw = _fetch(geo_url, timeout=20)
    data = json.loads(raw.decode("utf-8", "replace"))
    places = data.get("results") or []
    if not places:
        raise RuntimeError("I could not find a city named %s." % city)
    place = places[0]
    name = place.get("name", city)
    country = place.get("country", "")
    forecast_url = "%s?%s" % (api_endpoint, urllib.parse.urlencode({
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "forecast_days": 1,
    }))
    _final, _ctype, raw = _fetch(forecast_url, timeout=20)
    data = json.loads(raw.decode("utf-8", "replace"))
    current = data.get("current") or {}
    daily = data.get("daily") or {}
    code = current.get("weather_code")
    desc = _WEATHER_CODES.get(code, "unknown sky")
    lines = ["Weather in %s%s right now: %s, %.1f degrees C." % (
        name, (", " + country) if country else "", desc, float(current.get("temperature_2m", 0)),
    )]
    lines.append("Feels like %.1f C. Humidity %s%%. Wind %.1f km/h." % (
        float(current.get("apparent_temperature", 0)),
        current.get("relative_humidity_2m", "?"),
        float(current.get("wind_speed_10m", 0)),
    ))
    try:
        high = daily.get("temperature_2m_max", [None])[0]
        low = daily.get("temperature_2m_min", [None])[0]
        rain = (daily.get("precipitation_probability_max") or [None])[0]
        extra = []
        if high is not None and low is not None:
            extra.append("High %.1f C, low %.1f C." % (float(high), float(low)))
        if rain is not None:
            extra.append("Chance of rain %s%%." % rain)
        if extra:
            lines.append(" ".join(extra))
    except (TypeError, ValueError, IndexError):
        pass
    lines.append("Local time at the city: %s." % (current.get("time", "?").replace("T", " ")))
    return " ".join(lines)


def system_info():
    lines = []
    now = datetime.now()
    lines.append("Local time: %s" % now.strftime("%A %d %B %Y, %H:%M"))
    lines.append("Computer: %s | User: %s" % (os.environ.get("COMPUTERNAME", "?"), os.environ.get("USERNAME", "?")))
    lines.append("CPU cores: %s" % os.cpu_count())
    try:
        total, _used, free = shutil.disk_usage("C:\\")
        lines.append("C: drive: %.1f GB free of %.1f GB" % (free / 1e9, total / 1e9))
    except OSError:
        pass

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        mem = _MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            lines.append("Memory: %.1f GB free of %.1f GB (%d%% in use)" % (
                mem.ullAvailPhys / 1e9, mem.ullTotalPhys / 1e9, mem.dwMemoryLoad,
            ))
    except Exception:
        pass

    class _POWER(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
            ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
            ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    try:
        power = _POWER()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
            if power.BatteryLifePercent != 255:
                lines.append("Battery: %d%% (%s)" % (
                    power.BatteryLifePercent, "plugged in" if power.ACLineStatus == 1 else "on battery",
                ))
            else:
                lines.append("Battery: desktop PC, no battery")
    except Exception:
        pass
    return "\n".join(lines)


def _safe_command(command):
    low = str(command or "").lower()
    for pattern in _DANGER_PATTERNS:
        if re.search(pattern, low):
            return False
    return True


def run_command(command, cwd=None, timeout=60, confirm=True):
    cmd = str(command or "").strip()
    if not cmd:
        return "No command was given."
    if not _safe_command(cmd):
        return "Blocked for safety: this command can damage the PC (format, delete system folders, shut down, and similar). Do not try a workaround."
    if confirm:
        return "The user did not allow this command."
    work_dir = None
    if cwd:
        p = _resolve(cwd)
        if p.is_dir():
            work_dir = str(p)
    full = "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", full],
            cwd=work_dir, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return "The command took longer than %d seconds and was stopped." % timeout
    except OSError as exc:
        return "Could not run the command: %s" % exc
    out = proc.stdout.decode("utf-8", "replace").strip()
    err = proc.stderr.decode("utf-8", "replace").strip()
    result = out
    if err:
        result = (result + "\n" if result else "") + "ERROR: " + err
    if not result:
        result = "(no output)"
    if len(result) > 6000:
        result = result[:6000] + "\n... (output cut)"
    return "exit code %d\n%s" % (proc.returncode, result)


def _describe_reminders(items):
    if not items:
        return "There are no reminders or scheduled tasks."
    lines = []
    for item in items:
        due = item.get("due", "").replace("T", " ")[:16]
        kind = "task" if item.get("kind") == "routine" else "reminder"
        rep = item.get("repeat", "none")
        extra = "" if rep == "none" else " (repeats %s)" % rep
        text = item.get("text") or item.get("prompt") or ""
        if item.get("kind") == "routine":
            extra += " | runs=%d" % int(item.get("runs", 0) or 0)
            if item.get("last_run"):
                extra += " | last=%s" % str(item.get("last_run")).replace("T", " ")[:16]
            if item.get("last_result"):
                extra += " | result=%s" % str(item.get("last_result")).replace("\n", " ")[:180]
        lines.append("id=%s | %s | %s | %s%s" % (item.get("id"), due, kind, text, extra))
    return "\n".join(lines)


def _find_window(title):
    query = str(title or "").strip().lower()
    if not query:
        return None
    windows = automation.list_windows()
    for hwnd, name in windows:
        if name.lower() == query:
            return hwnd, name
    for hwnd, name in windows:
        if query in name.lower():
            return hwnd, name
    return None


def _delete_allowed(target):
    try:
        parts = [p.lower() for p in target.resolve().parts]
    except OSError:
        return False
    if len(parts) <= 2:
        return False
    if parts[1] in ("windows", "program files", "program files (x86)", "programdata"):
        return False
    return True


def _start_menu_roots():
    roots = []
    for base in (os.environ.get("ProgramData", ""), os.environ.get("APPDATA", "")):
        if base:
            root = os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs")
            if os.path.isdir(root):
                roots.append(root)
    return roots


def find_start_menu_app(name, roots=None):
    """Find a Windows Start Menu shortcut by full or partial app name."""
    query = " ".join(str(name or "").split()).lower()
    if not query:
        return ""
    ranked = []
    for root in (roots if roots is not None else _start_menu_roots()):
        for current, dirs, files in os.walk(root):
            for filename in files:
                stem, ext = os.path.splitext(filename)
                if ext.lower() not in (".lnk", ".url"):
                    continue
                low = stem.lower()
                path = os.path.join(current, filename)
                if low == query:
                    return path
                if low.startswith(query):
                    ranked.append((0, len(low), path))
                elif query in low:
                    ranked.append((1, len(low), path))
    if ranked:
        ranked.sort()
        return ranked[0][2]
    return ""


def daily_briefing(city="", cfg=None, name=""):
    """Gather a short Jarvis-style briefing from local data and optional weather."""
    cfg = cfg or {}
    now = datetime.now()
    greeting = "Good morning" if now.hour < 12 else ("Good afternoon" if now.hour < 18 else "Good evening")
    store = memory.get_store()
    profile_name = " ".join(str(name or "").split())[:60]
    profile = {}
    snap = {}
    try:
        profile = store.profile()
        if not profile_name:
            profile_name = " ".join(str(profile.get("name") or "").split())[:60]
        snap = store.snapshot()
    except Exception:
        pass
    lines = ["%s%s. It is %s." % (greeting, (", " + profile_name) if profile_name else "",
                                  now.strftime("%A %d %B %Y, %H:%M"))]
    city = str(city or "").strip()
    if city:
        try:
            lines.append("Weather for %s: %s" % (city, " ".join(get_weather(city, cfg=cfg).split())))
        except Exception as exc:
            lines.append("Weather: could not get it right now (%s)." % str(exc)[:140])
    else:
        lines.append("Weather: not checked (no city given).")
    try:
        pc_lines = [line for line in system_info().splitlines()
                    if line.startswith(("Memory:", "C: drive:", "Battery:"))]
        if pc_lines:
            lines.append("PC: " + " | ".join(pc_lines) + ".")
    except Exception:
        pass
    reminders = []
    for item in snap.get("reminders", []) or []:
        if isinstance(item, dict) and not item.get("done"):
            reminders.append(item)
    reminders.sort(key=lambda item: str(item.get("due") or ""))
    if reminders:
        parts = []
        for item in reminders[:5]:
            due = str(item.get("due") or "").replace("T", " ")[:16]
            parts.append("%s (%s)" % (item.get("text") or "Task", due or "no time"))
        more = "" if len(reminders) <= 5 else " and %d more" % (len(reminders) - 5)
        lines.append("Reminders and tasks (%d pending): %s%s." % (len(reminders), "; ".join(parts), more))
    else:
        lines.append("Reminders and tasks: none pending.")
    plans = " ".join(str(profile.get("plans") or "").split())[:220]
    if plans:
        lines.append("Your plans: " + plans + ("." if not plans.endswith(".") else ""))
    try:
        events = notebook.today_events()
        if events:
            lines.append("Today's meetings and schedule: " + "; ".join(
                notebook.event_line(item).split("  ", 2)[-1].strip() for item in events[:8]) + ".")
        else:
            lines.append("Today's meetings and schedule: none added yet.")
    except Exception:
        pass
    try:
        unseen = notebook.missed_calls(unseen_only=True, limit=10)
        if unseen:
            lines.append("You missed %d call%s: %s. Ask if you want them marked as seen." % (
                len(unseen), "" if len(unseen) == 1 else "s",
                "; ".join(item.get("text", "Missed call") + " (" + str(item.get("when", "")) + ")" for item in unseen)))
        else:
            lines.append("Missed calls: none new.")
        recent_notes = notebook.list_notes(limit=5)
        if recent_notes:
            lines.append("Recent notes: " + "; ".join(
                "%s (%s)" % (item.get("text", "")[:120], str(item.get("when", ""))[:16]) for item in recent_notes) + ".")
    except Exception:
        pass
    try:
        lines.append("Devices: " + " ".join(devices.devices_summary().split()))
    except Exception:
        pass
    try:
        items = workflows.list_workflows()
        if items:
            active = sum(1 for item in items if str(item.get("status") or "").lower() == "active")
            lines.append("Workflows: %d total, %d active." % (len(items), active))
    except Exception:
        pass
    if homekit.configured(cfg):
        try:
            lines.append("Smart home: " + homekit.status(cfg))
        except homekit.HomeError as exc:
            lines.append("Smart home: " + str(exc))
    else:
        lines.append("Smart home: not set up. Add it in Panel > Home > Smart home.")
    return "\n".join(lines)


def execute_tool(name, args, cfg, hooks=None):
    """Run one tool and return a text result for the model."""
    args = args if isinstance(args, dict) else {}
    cfg = cfg or {}
    store = memory.get_store()

    if name in CONTROL_TOOLS and not cfg.get("allow_control", True):
        return "PC control is turned off in Clicker settings. Ask the user to turn it on."
    if name in FILE_TOOLS and not cfg.get("allow_files", True):
        return "File access is turned off in Clicker settings. Ask the user to turn it on."
    if name == "run_command" and not cfg.get("allow_commands", True):
        return "Running commands is turned off in Clicker settings. Ask the user to turn it on."

    block = modes.mode_block(name, args, cfg)
    if block:
        return block
    if cfg.get("safety_gate"):
        sensitive = modes.sensitive_reason(name, args)
        if sensitive:
            allowed = False
            if hooks is not None and hasattr(hooks, "confirm"):
                allowed = bool(hooks.confirm("Clicker wants to %s. Allow this?" % sensitive))
            if not allowed:
                return "Stopped: Clicker needs your OK before it can %s." % sensitive
    if name in CONTROL_TOOLS and (cfg.get("action_speed") or "").strip().lower() in modes.SPEEDS:
        delay = modes.action_delay(cfg)
        if delay > 0:
            time.sleep(delay)

    try:
        if name == "move_mouse":
            x, y = _point(args)
            automation.move_to(x, y)
            return "Moved the mouse to the point."
        if name == "click":
            if "x" in args and "y" in args:
                x, y = _point(args)
            else:
                x = y = None
            if modes.current_mode(cfg) == "background":
                if x is None or y is None:
                    x, y = screen_mod.cursor_pos()
                ok, msg = automation.background_click(x, y)
                return msg
            automation.click(x, y, args.get("button", "left"), bool(args.get("double", False)))
            return "Clicked."
        if name == "drag_mouse":
            vx, vy, vw, vh = virtual_screen()
            start = to_screen(float(args.get("from_x", 500)), float(args.get("from_y", 500)), (vx, vy, vw, vh))
            end = to_screen(float(args.get("to_x", 500)), float(args.get("to_y", 500)), (vx, vy, vw, vh))
            automation.drag(start[0], start[1], end[0], end[1], args.get("duration", 0.5), args.get("button", "left"))
            return "Dragged from (%d, %d) to (%d, %d)." % (start[0], start[1], end[0], end[1])
        if name == "type_text":
            text = str(args.get("text", ""))
            if modes.current_mode(cfg) == "background":
                ok, msg = automation.background_type_text(text)
                return msg
            automation.type_text(text)
            return "Typed %d characters." % len(text)
        if name == "press_key":
            hold = args.get("hold", 0)
            automation.press_key(args.get("keys", ""), hold=hold)
            try:
                held = float(hold or 0.0)
            except (TypeError, ValueError):
                held = 0.0
            if held > 0:
                return "Held %s for %.1f seconds." % (args.get("keys", ""), min(5.0, held))
            return "Pressed %s." % args.get("keys", "")
        if name == "scroll":
            x = y = None
            if "x" in args and "y" in args:
                x, y = _point(args)
            automation.scroll(args.get("amount", 3), x, y)
            return "Scrolled."
        if name == "wait":
            try:
                seconds = float(args.get("seconds", 1))
            except (TypeError, ValueError):
                seconds = 1.0
            time.sleep(max(0.2, min(5.0, seconds)))
            return "Waited."
        if name == "open_app":
            label = str(args.get("name", "")).strip()
            if not label:
                return "No app name was given."
            target = APP_ALIASES.get(label.lower(), "")
            if target:
                try:
                    os.startfile(target)
                except Exception:
                    subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
                return "Asked Windows to open %s." % label
            shortcut = find_start_menu_app(label)
            if shortcut:
                try:
                    os.startfile(shortcut)
                    shown = os.path.splitext(os.path.basename(shortcut))[0]
                    return "Opened %s from the Start Menu (%s)." % (label, shown)
                except Exception:
                    pass
            try:
                os.startfile(label)
            except Exception:
                subprocess.Popen(["cmd", "/c", "start", "", label], creationflags=CREATE_NO_WINDOW)
            return "Asked Windows to open %s." % label
        if name == "open_url":
            url = str(args.get("url", "")).strip()
            if not url:
                return "No web address was given."
            if "://" not in url:
                url = "https://" + url
            webbrowser.open(url)
            return "Opened %s in the browser." % url
        if name == "open_file":
            target = _resolve(args.get("path"))
            if not target.exists():
                return "That path does not exist: %s" % target
            os.startfile(str(target))
            return "Opened %s." % target
        if name == "get_clipboard":
            text = automation.get_clipboard()
            if not text:
                return "The clipboard has no text."
            return "Clipboard text (%d characters):\n%s" % (len(text), text[:4000])
        if name == "set_clipboard":
            text = str(args.get("text", ""))
            automation.set_clipboard(text)
            return "Put %d characters on the clipboard." % len(text)
        if name == "take_screenshot":
            if args.get("path"):
                target = _resolve(args["path"])
                if target.suffix.lower() != ".png":
                    target = target.with_suffix(".png")
            else:
                folder = Path(output_dir("screenshots", cfg))
                target = folder / ("screenshot_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
            saved, width, height = screen_mod.save_screenshot(str(target))
            return "Saved a screenshot to %s (%d x %d)." % (saved, width, height)
        if name == "list_monitors":
            monitors = screen_mod.list_monitors()
            lines = []
            for index, mon in enumerate(monitors, 1):
                lines.append("Screen %d%s: %d x %d at (%d, %d)" % (
                    index, " (main)" if mon.get("primary") else "",
                    mon["width"], mon["height"], mon["left"], mon["top"],
                ))
            return "Monitors: %d\n%s" % (len(monitors), "\n".join(lines))
        if name == "list_windows":
            windows = automation.list_windows()
            if not windows:
                return "No open windows were found."
            lines = ["%s  (handle %d)" % (title[:90], hwnd) for hwnd, title in windows[:40]]
            return "Open windows (newest focus may not be first):\n" + "\n".join(lines)
        if name == "focus_window":
            found = _find_window(args.get("title", ""))
            if not found:
                return "No open window matches that title. Use list_windows to see the titles."
            hwnd, title = found
            ok = automation.focus_window_handle(hwnd)
            return ("Brought '%s' to the front." % title) if ok else ("Tried to bring '%s' to the front, but Windows kept another window in front." % title)
        if name == "close_window":
            found = _find_window(args.get("title", ""))
            if not found:
                return "No open window matches that title. Use list_windows to see the titles."
            hwnd, title = found
            ok = automation.close_window_handle(hwnd)
            return ("Asked '%s' to close." % title) if ok else ("Could not close '%s'." % title)
        if name == "lock_screen":
            ok = automation.lock_screen()
            return "Locked the PC." if ok else "Windows did not lock the screen."
        if name == "system_info":
            return system_info()
        if name == "list_files":
            target = _resolve(args.get("path"))
            if not target.exists():
                return "That folder does not exist: %s" % target
            if target.is_file():
                return "That is a file, not a folder: %s" % target
            entries = sorted(target.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))[:150]
            lines = []
            for entry in entries:
                try:
                    if entry.is_dir():
                        lines.append("[dir]  %s" % entry.name)
                    else:
                        lines.append("%9d  %s" % (entry.stat().st_size, entry.name))
                except OSError:
                    lines.append("?????????  %s" % entry.name)
            if not lines:
                return "The folder %s is empty." % target
            more = "\n(more items not shown)" if len(list(target.iterdir())) > 150 else ""
            return "Folder: %s\n%s%s" % (target, "\n".join(lines), more)
        if name == "read_file":
            target = _resolve(args.get("path"))
            if not target.is_file():
                return "File not found: %s" % target
            limit = int(args.get("max_chars") or 8000)
            limit = max(200, min(30000, limit))
            text = target.read_bytes()[:800000].decode("utf-8", "replace")
            if len(text) > limit:
                return text[:limit] + "\n... (cut, the file is longer)"
            return text or "(the file is empty)"
        if name == "write_file":
            target = _resolve(args.get("path"))
            content = args.get("content")
            content = "" if content is None else str(content)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return "Wrote %d characters to %s" % (len(content), target)
        if name == "replace_in_file":
            return coding.replace_in_file(args.get("path"), args.get("find"), args.get("replace"), bool(args.get("all", False)))
        if name == "search_in_files":
            return coding.search_in_files(_resolve(args.get("folder")), args.get("query", ""), args.get("extensions", ""), args.get("limit", 40))
        if name == "project_overview":
            return coding.project_overview(_resolve(args.get("path")))
        if name == "test_project":
            return coding.test_project(_resolve(args.get("folder")), run_tests=bool(args.get("run_tests", True)),
                                        allow_commands=bool(cfg.get("allow_commands", True)))
        if name == "game_design_doc":
            folder = _resolve(args["folder"]) if args.get("folder") else None
            return coding.game_design_doc(args.get("title", ""), args.get("idea", ""), folder)
        if name == "search_files":
            pattern = str(args.get("pattern") or "").strip()
            if not pattern:
                return "Give a name pattern, like *.pdf."
            base = _resolve(args.get("path"))
            if not base.is_dir():
                return "That folder does not exist: %s" % base
            try:
                limit = max(1, min(200, int(args.get("limit") or 40)))
            except (TypeError, ValueError):
                limit = 40
            low_pattern = pattern.lower()
            matches = []
            for root_dir, dirs, files in os.walk(str(base), onerror=lambda _e: None):
                for entry in dirs + files:
                    if fnmatch.fnmatch(entry.lower(), low_pattern):
                        matches.append(os.path.join(root_dir, entry))
                        if len(matches) >= limit:
                            break
                if len(matches) >= limit:
                    break
            if not matches:
                return "No files or folders match %s in %s." % (pattern, base)
            return "Found %d match(es):\n%s" % (len(matches), "\n".join(matches))
        if name == "create_project":
            from . import projectkit
            folder = _resolve(args.get("folder")) if args.get("folder") else None
            info = projectkit.create_project(
                args.get("idea", "") or args.get("title", ""), folder,
                args.get("title", ""), args.get("kind", "auto"), root=output_dir("projects", cfg))
            return projectkit.format_project(info)
        if name == "make_folder":
            target = _resolve(args.get("path"))
            target.mkdir(parents=True, exist_ok=True)
            return "Folder is ready: %s" % target
        if name == "rename_file":
            source = _resolve(args.get("path"))
            if not source.exists():
                return "That path does not exist: %s" % source
            new_name = str(args.get("new_name", "")).strip()
            if not new_name or new_name in (".", "..") or any(ch in new_name for ch in "/\\:"):
                return "Give a new name only, with no folder path, slashes or colon."
            destination = source.parent / new_name
            if destination.exists():
                return "A file or folder with that name already exists: %s" % destination
            source.rename(destination)
            return "Renamed %s to %s" % (source, destination)
        if name in ("copy_file", "move_file"):
            source = _resolve(args.get("source"))
            if not source.exists():
                return "That path does not exist: %s" % source
            destination = _resolve(args.get("destination"))
            if destination.is_dir():
                destination = destination / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if name == "copy_file":
                if source.is_dir():
                    shutil.copytree(str(source), str(destination), dirs_exist_ok=True)
                else:
                    shutil.copy2(str(source), str(destination))
                return "Copied %s to %s" % (source, destination)
            shutil.move(str(source), str(destination))
            return "Moved %s to %s" % (source, destination)
        if name == "delete_file":
            target = _resolve(args.get("path"))
            if not target.exists():
                return "That path does not exist: %s" % target
            if not _delete_allowed(target):
                return "Blocked for safety: Clicker will not delete system folders or drive roots."
            if hooks is not None and hasattr(hooks, "confirm"):
                kind = "folder" if target.is_dir() else "file"
                if not hooks.confirm("Delete this %s?\n\n%s" % (kind, target)):
                    return "The user did not allow the delete."
            if target.is_dir():
                try:
                    target.rmdir()
                except OSError:
                    return "That folder is not empty. Delete or move its files first: %s" % target
                return "Deleted the empty folder %s." % target
            target.unlink()
            return "Deleted the file %s." % target
        if name == "run_command":
            cmd = str(args.get("command", ""))
            if not _safe_command(cmd):
                return run_command(cmd, None, 60, confirm=False)
            if cfg.get("ask_commands", True):
                allowed = True
                if hooks is not None and hasattr(hooks, "confirm"):
                    allowed = hooks.confirm("Clicker wants to run this command:\n\n%s" % cmd[:800])
                if not allowed:
                    return run_command(cmd, None, 60, confirm=True)
            return run_command(cmd, args.get("cwd"), 60, confirm=False)
        if name == "create_image":
            return create_image(
                args.get("prompt", ""), args.get("path"),
                args.get("width", 1024), args.get("height", 1024), cfg=cfg,
                open_after=bool(args.get("open_after", False)), style=args.get("style"),
            )
        if name == "make_game_art":
            folder = str(args.get("folder") or "").strip()
            if not folder:
                folder = str(Path(output_dir("games", cfg)) / "game_art")
            return artkit.make_game_art(
                _resolve(folder), args.get("theme", ""), args.get("style", "pixel_art"),
                args.get("accent", ""), args.get("sprites", 4), args.get("width", 1280), args.get("height", 720),
            )
        if name == "web_search":
            return web_search(args.get("query", ""), cfg=cfg)
        if name == "open_webpage":
            return open_webpage(args.get("url", ""), args.get("max_chars", 6000))
        if name == "browser":
            return browser_control(args, cfg=cfg, hooks=hooks)
        if name == "get_weather":
            return get_weather(args.get("city", ""), cfg=cfg)
        if name == "computer_mode":
            action = str(args.get("action") or "get").strip().lower()
            hook_app = getattr(hooks, "app", None) if hooks is not None else None
            if action in ("get", "status", "show"):
                return modes.mode_summary(cfg)
            if action in ("set", "mode", "switch"):
                try:
                    mode = modes.set_mode(cfg, args.get("mode", "drive"))
                except ValueError as exc:
                    return str(exc)
                if hook_app is not None and isinstance(getattr(hook_app, "cfg", None), dict):
                    hook_app.cfg["action_mode"] = mode
                    try:
                        save_config(hook_app.cfg)
                    except OSError:
                        pass
                return "Action mode set.\n" + modes.mode_summary(cfg)
            if action in ("speed", "set_speed"):
                try:
                    speed = modes.set_speed(cfg, args.get("speed", "balanced"))
                except ValueError as exc:
                    return str(exc)
                if hook_app is not None and isinstance(getattr(hook_app, "cfg", None), dict):
                    hook_app.cfg["action_speed"] = speed
                    try:
                        save_config(hook_app.cfg)
                    except OSError:
                        pass
                return "Action speed set to %s.\n%s" % (speed, modes.mode_summary(cfg))
            if action in ("reset", "default"):
                modes.set_mode(cfg, "drive")
                modes.set_speed(cfg, "balanced")
                if hook_app is not None and isinstance(getattr(hook_app, "cfg", None), dict):
                    hook_app.cfg["action_mode"] = "drive"
                    hook_app.cfg["action_speed"] = "balanced"
                    try:
                        save_config(hook_app.cfg)
                    except OSError:
                        pass
                return "Action mode reset.\n" + modes.mode_summary(cfg)
            return "Unknown computer_mode action. Use get, set, speed or reset."
        if name == "agents":
            return agents.execute_agents(args, cfg=cfg)
        if name == "suggestions":
            return suggestions.execute_suggestions(args, cfg=cfg, hooks=hooks)
        if name == "get_news":
            return news.execute_news(args)
        if name == "media":
            return media.execute_media(args)
        if name == "timer":
            return timers.execute_timer(args, store=store)
        if name == "knowledge":
            action = str(args.get("action") or "search").strip().lower()
            if action in ("add_file", "learn_file", "ingest_file", "file", "learn", "add_document") and not cfg.get("allow_files", True):
                return "File access is turned off in Clicker settings. Ask the user to turn it on."
            return knowledge.execute_knowledge(args)
        if name == "deep_research":
            return research.execute_research(args, cfg=cfg)
        if name == "local_ai":
            return localai.execute_local_ai(args, cfg=cfg)
        if name == "mcp":
            action = str(args.get("action") or "list_servers").strip().lower()
            if action in ("add_server", "add", "save", "call", "run", "use") and not cfg.get("allow_commands", True):
                return "Running commands is turned off in Clicker settings. Ask the user to turn it on to add or run MCP servers."
            return mcp.execute_mcp(args)
        if name == "daily_briefing":
            return daily_briefing(args.get("city", ""), cfg, name=args.get("name", ""))
        if name == "notes":
            return notebook.execute_notes(args)
        if name == "schedule":
            return notebook.execute_schedule(args)
        if name == "device_status":
            return devices.execute_device_status(args)
        if name == "home_assistant":
            try:
                return homekit.execute_tool(args.get("action", "list"), args, cfg)
            except homekit.HomeError as exc:
                return str(exc)
        if name == "bluetooth_audio":
            from . import bt_audio
            action = str(args.get("action", "list")).strip().lower()
            target = str(args.get("name", "") or args.get("device", "")).strip()
            if action in ("list", "devices", "status"):
                return bt_audio.describe_headphones()
            if action in ("connect", "on"):
                return bt_audio.connect_headphone(target)[1]
            if action in ("disconnect", "off"):
                return bt_audio.disconnect_headphone(target)[1]
            if action in ("settings", "pair", "open"):
                return bt_audio.open_bluetooth_settings()[1]
            if action in ("diagnose", "check", "test"):
                return bt_audio.diagnose_bluetooth()
            if action in ("repair", "fix"):
                return bt_audio.repair_bluetooth(target)
            if action in ("forget", "unpair", "remove"):
                return bt_audio.forget_bluetooth_device(target)[1]
            if action == "radio":
                state = str(args.get("state", "toggle") or "toggle").strip().lower()
                if state in ("on", "true", "1", "enable"):
                    return bt_audio.set_bluetooth_radio(True)[1]
                if state in ("off", "false", "0", "disable"):
                    return bt_audio.set_bluetooth_radio(False)[1]
                return bt_audio.toggle_bluetooth_radio()[1]
            return ("Unknown Bluetooth action '%s'. Use list, connect, disconnect, diagnose, repair, radio, "
                    "forget, settings or pair." % action)
        if name == "add_reminder":
            entry = store.add_reminder(args.get("text", ""), args.get("due", ""), args.get("repeat", "none"))
            return "Added reminder id=%s for %s. %s" % (entry["id"], entry["due"].replace("T", " "), entry["text"])
        if name == "add_routine":
            prompt_text = str(args.get("prompt", "")).strip()
            label = str(args.get("text", "") or prompt_text).strip()
            entry = store.add_reminder(label, args.get("due", ""), args.get("repeat", "none"),
                                       kind="routine", prompt=prompt_text)
            return "Added scheduled task id=%s for %s. %s" % (entry["id"], entry["due"].replace("T", " "), entry["text"])
        if name == "list_reminders":
            return _describe_reminders(store.list_reminders())
        if name == "run_task":
            rid = str(args.get("id", "")).strip()
            entry = store.get_reminder(rid)
            if not entry:
                return "No reminder or task has that id."
            if entry.get("kind") != "routine":
                return "That id is a reminder, not a scheduled task."
            hook_app = getattr(hooks, "app", None) if hooks is not None else None
            if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "start_routine"):
                hook_app.post(lambda e=entry: hook_app.start_routine(e))
                return "Task %s (%s) will run now, right after this answer." % (rid, entry.get("text", ""))
            return "I can only run tasks while the Clicker app is open."
        if name == "get_task_result":
            rid = str(args.get("id", "")).strip()
            entry = store.get_reminder(rid)
            if not entry:
                return "No reminder or task has that id."
            if not entry.get("last_result"):
                return "The task %s has not produced a result yet." % rid
            return "Task %s (%s) last ran %s (%d runs):\n%s" % (
                rid, entry.get("text", ""), str(entry.get("last_run", "")).replace("T", " ")[:16],
                int(entry.get("runs", 0) or 0), entry.get("last_result", ""))
        if name == "complete_reminder":
            found = store.complete_reminder(str(args.get("id", "")).strip())
            return ("Marked done: %s" % found) if found else "No reminder has that id."
        if name == "delete_reminder":
            found = store.delete_reminder(str(args.get("id", "")).strip())
            return ("Deleted: %s" % found) if found else "No reminder has that id."
        if name == "remember":
            item = store.add_fact(args.get("text", ""))
            return "Saved to memory: %s" % item["text"]
        if name == "recall":
            facts = store.list_facts(args.get("query", ""))
            if not facts:
                return "I have nothing saved about that."
            return "Saved facts:\n" + "\n".join("- " + f for f in facts)
        if name == "forget":
            removed = store.forget_fact(args.get("text", ""))
            return ("Forgot: %s" % removed) if removed else "I did not find that fact."
        if name == "save_skill":
            item = store.add_skill(args.get("name", ""), args.get("steps", ""))
            return "Saved skill '%s'. You can use it again later." % item["name"]
        if name == "list_skills":
            skills = store.list_skills()
            if not skills:
                return "No skills are saved yet."
            return "Saved skills:\n" + "\n".join("- %s: %s" % (s["name"], s["steps"][:90]) for s in skills)
        if name == "get_skill":
            skill = store.get_skill(args.get("name", ""))
            if not skill:
                return "No saved skill has that name. Use list_skills to see them."
            return "Skill '%s':\n%s" % (skill["name"], skill["steps"])
        if name == "delete_skill":
            removed = store.delete_skill(args.get("name", ""))
            return ("Deleted the skill '%s'." % removed) if removed else "No saved skill has that name."
        if name == "annotate_screen":
            raw_marks = args.get("marks")
            if not isinstance(raw_marks, list) or not raw_marks:
                return "Give a list of marks to draw on the screen."
            marks = [m for m in raw_marks if isinstance(m, dict)][:12]
            if hooks is None or not hasattr(hooks, "annotate"):
                return "Drawing on the screen is not available right now."
            hooks.annotate(marks)
            return "Drew %d marks on the screen. The user can see them now." % len(marks)
        if name == "make_game":
            kind = str(args.get("kind") or "platformer")
            folder = args.get("folder")
            if not folder:
                folder = str(Path(output_dir("games", cfg)) / (kind + "_game"))
            return gamekit.create_game(kind, folder, args.get("title"), args.get("accent", "#3b82f6"))
        if name == "make_game_from_idea":
            folder = args.get("folder") or str(Path(output_dir("games", cfg)) / ("idea_" + time.strftime("%Y%m%d_%H%M%S")))
            return gamekit.create_game_from_idea(args.get("idea", ""), folder, args.get("title"),
                                                 args.get("accent", "#3b82f6"))
        if name == "add_game_level":
            return gamekit.add_level(_resolve(args.get("folder")), args.get("kind"), args.get("idea", ""), args.get("name"))
        if name == "remake_game":
            source = str(args.get("source", "") or args.get("name", "") or args.get("folder", "")).strip()
            if not source:
                return "Tell me which game to remake."
            info = gamekit.remake_game_from_library(
                source, title=str(args.get("title", "") or ""), idea=str(args.get("idea", "") or ""))
            lines = [
                "Remade '%s' as your own game '%s' (%s) in %s." % (
                    info["source"], info["title"], info.get("kind_label", info.get("kind", "")), info["folder"]),
                "It has %d levels. Open index.html there to play it, or open My games on the phone to play or install it."
                % info.get("levels", 0),
            ]
            if info.get("art"):
                lines.append("Copied your own images: %s." % ", ".join(info["art"]))
            lines.append("This is your own new version with fresh code and levels, made from your idea.")
            return "\n".join(lines)
        if name == "make_design":
            kind = str(args.get("kind") or "poster")
            folder = args.get("folder")
            if not folder:
                folder = str(Path(output_dir("designs", cfg)) / (kind + "_design"))
            return designkit.create_design(kind, folder, args.get("title"), args.get("subtitle"),
                                           args.get("accent", "#3b82f6"), args.get("text", ""),
                                           open_after=bool(args.get("open_after", True)))
        if name == "create_3d_model":
            return model3d.create_3d_model(
                args.get("shape", "cube"), args.get("path"), args.get("size", 1.0),
                args.get("color", "#3b82f6"), args.get("height"), cfg=cfg,
                open_after=bool(args.get("open_after", False)),
            )
        if name == "image_to_3d":
            return model3d.image_to_3d(
                args.get("image", ""), args.get("path"), args.get("width", 1.0), args.get("height", 0.25),
                args.get("grid", 40), args.get("color"), open_after=bool(args.get("open_after", False)),
            )
        if name == "show_numbers":
            global _NUMBERED
            controls = automation.list_controls(40)
            if not controls:
                return ("I could not read the clickable controls of the active window. Take a screenshot and point to "
                        "the target yourself, or ask the user to click the window first.")
            _NUMBERED = controls
            vx, vy, vw, vh = virtual_screen()
            if hooks is not None and hasattr(hooks, "annotate"):
                hooks.annotate(localcmd.number_marks(controls, vx, vy, vw, vh))
            rows = localcmd.format_controls(controls)
            rows = ["%s  (x=%d, y=%d)" % (row, round((c["x"] - vx) / float(vw) * 1000), round((c["y"] - vy) / float(vh) * 1000))
                    for row, c in zip(rows, controls)]
            return "Numbered %d controls on the active window. Use click_number, or click the position.\n%s" % (len(rows), "\n".join(rows))
        if name == "click_number":
            try:
                number = int(args.get("number"))
            except (TypeError, ValueError):
                return "Give a control number from the show_numbers list."
            if not (1 <= number <= len(_NUMBERED)):
                return "No control number %d. Call show_numbers first." % number
            control = _NUMBERED[number - 1]
            automation.click(int(control["x"]), int(control["y"]))
            return "Clicked %d: %s '%s'." % (number, control.get("type", "Control"), str(control.get("name", ""))[:60])
        if name == "streamer_coach":
            fields = {key: args.get(key) for key in ("name", "platform", "handle", "followers", "avg_viewers", "games",
                                                     "schedule", "setup", "goals", "hours") if key in args}
            return streamer.streamer_coach(args.get("action", "review"), **fields)
        if name == "find_tutorials":
            return find_tutorials(args.get("topic", ""), args.get("kind", "video"), cfg=cfg, limit=args.get("limit", 5))
        if name == "accounts":
            from . import accounts as accounts_mod
            fields = {key: args.get(key) for key in ("service", "email", "label", "password", "notes", "query",
                                                     "imap_host", "smtp_host") if key in args}
            return accounts_mod.accounts_tool(args.get("action", "list"), **fields)
        if name == "gmail":
            from . import accounts as accounts_mod
            fields = {key: args.get(key) for key in ("account", "uid", "text", "limit", "unread_only", "to",
                                                     "subject", "body", "cc") if key in args}
            return accounts_mod.gmail_tool(args.get("action", "inbox"), **fields)
        if name == "edit_image":
            return artkit.edit_image(args.get("image_path", ""), args.get("output_path"), args.get("action", "resize"),
                                     args.get("width"), args.get("height"), args.get("x", 0), args.get("y", 0),
                                     args.get("crop_w"), args.get("crop_h"), args.get("angle", 0),
                                     args.get("radius", 24), args.get("text", ""), args.get("blur_radius", 6))
        if name == "workflow":
            from . import workflows
            action = str(args.get("action", "list")).strip().lower()
            wid = str(args.get("id", "")).strip()
            hook_app = getattr(hooks, "app", None) if hooks is not None else None
            current_wid = getattr(hook_app, "_workflow_id", "") if hook_app is not None else ""

            def workflow_entry(require_all=False):
                if wid:
                    return workflows.get(wid)
                if current_wid:
                    return workflows.get(current_wid)
                active_now = workflows.active_workflows()
                if active_now:
                    return active_now[-1]
                if require_all:
                    items = workflows.list_workflows()
                    return items[-1] if items else None
                return None

            if action in ("start", "new", "add"):
                goal = str(args.get("goal", "")).strip()
                if not goal:
                    return "Tell me what the workflow should do first."
                try:
                    entry = workflows.create(goal, name=args.get("name", ""), repo=args.get("repo", ""),
                                             folder=args.get("folder", ""))
                except ValueError as exc:
                    return str(exc)
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "begin_workflow"):
                    hook_app.post(lambda w=entry["id"]: hook_app.begin_workflow(w))
                    return ("Started workflow %s (%s). It is active and runs in turns with other active workflows, "
                            "round by round. Manage it on the PC Workflows tab or the phone Workflows page."
                            % (entry["id"], entry["name"]))
                return ("Saved workflow %s (%s). Ask Clicker to resume it to start it."
                        % (entry["id"], entry["name"]))
            if action in ("list", "all"):
                return workflows.describe_workflows()
            if action in ("status", "show"):
                entry = workflow_entry()
                if not entry:
                    return workflows.describe_workflows() if not wid else "No workflow has that id."
                return ("Workflow %s: %s\nName: %s\nStatus: %s\nRound: %d\nGoal: %s\nRepo: %s\nFolder: %s\nLast result: %s"
                        % (entry.get("id"), entry.get("name"), entry.get("name"), entry.get("status"),
                           int(entry.get("round", 0) or 0), entry.get("goal", ""), entry.get("repo") or "none",
                           entry.get("folder") or "none", entry.get("last_result") or "none yet"))
            if action in ("pause", "hold"):
                entry = workflow_entry()
                if not entry:
                    return "No active workflow to pause."
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "pause_workflow"):
                    hook_app.post(lambda w=entry["id"]: hook_app.pause_workflow(w))
                else:
                    workflows.set_status(entry["id"], "paused", "Paused by the user.")
                return "Paused workflow %s (%s)." % (entry["id"], entry.get("name"))
            if action in ("resume", "continue", "run"):
                entry = workflow_entry(require_all=True)
                if not entry:
                    return "No workflow to resume. Start one with workflow action start and a goal."
                workflows.update(entry["id"], status="active", errors=0)
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "begin_workflow"):
                    hook_app.post(lambda w=entry["id"]: hook_app.begin_workflow(w))
                return "Workflow %s (%s) is active. It runs in turns with other active workflows." % (
                    entry["id"], entry.get("name"))
            if action in ("stop", "cancel"):
                entry = workflow_entry()
                if not entry:
                    return "No active workflow to stop."
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "stop_workflow"):
                    hook_app.post(lambda w=entry["id"]: hook_app.stop_workflow(w))
                else:
                    workflows.set_status(entry["id"], "stopped", "Stopped by the user.")
                return "Stopped workflow %s (%s)." % (entry["id"], entry.get("name"))
            if action in ("delete", "remove"):
                if not wid:
                    return "Give the workflow id from workflow list to delete it."
                entry = workflows.get(wid)
                if not entry:
                    return "No workflow has that id."
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "delete_workflow"):
                    hook_app.post(lambda w=entry["id"]: hook_app.delete_workflow(w))
                else:
                    workflows.delete(entry["id"])
                return "Deleted workflow %s (%s)." % (entry["id"], entry.get("name"))
            return ("Unknown workflow action '%s'. Use start, list, status, pause, resume, stop or delete." % action)
        if name == "mission":
            from . import autonomy
            action = str(args.get("action", "list")).strip().lower()
            mid = str(args.get("id", "")).strip()
            hook_app = getattr(hooks, "app", None) if hooks is not None else None
            if action in ("start", "run", "new"):
                goal = str(args.get("goal", "")).strip()
                if not goal:
                    return "Give the mission a goal first."
                entry = autonomy.create(goal)
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "begin_mission"):
                    hook_app.post(lambda m=entry["id"]: hook_app.begin_mission(m))
                    return ("Started mission %s: %s. It runs by itself after this answer, round after round, until it is done "
                            "or needs you. Press Esc or Stop to pause." % (entry["id"], entry["goal"][:120]))
                return "Saved mission %s: %s. Ask Clicker to resume it to start it." % (entry["id"], entry["goal"][:120])
            if action in ("list", "all"):
                items = autonomy.list_missions()
                if not items:
                    return "No missions yet. Give Clicker a big goal to work on by itself."
                lines = ["Missions:"]
                for item in items[-15:]:
                    lines.append("- %s | %s | round %d | %s%s" % (
                        item.get("id"), item.get("status"), int(item.get("round", 0) or 0), item.get("goal", "")[:100],
                        (" | last: " + str(item.get("last_result", ""))[:100]) if item.get("last_result") else ""))
                return "\n".join(lines)
            if action in ("status", "show"):
                entry = autonomy.get(mid) if mid else (autonomy.active_mission() or (autonomy.list_missions() or [None])[-1])
                if not entry:
                    return "No mission found."
                return "Mission %s: %s\nStatus: %s\nRound: %d\nGoal: %s\nLast result: %s" % (
                    entry.get("id"), entry.get("goal", ""), entry.get("status"), int(entry.get("round", 0) or 0),
                    entry.get("goal", ""), entry.get("last_result", "") or "none yet")
            if action in ("pause", "hold"):
                entry = autonomy.get(mid) if mid else autonomy.active_mission()
                if not entry:
                    return "No active mission to pause."
                autonomy.set_status(entry["id"], "paused", "Paused by the user.")
                if hook_app is not None and getattr(hook_app, "_mission_id", "") == entry["id"] and getattr(hook_app, "busy", False):
                    hook_app.post(hook_app.cancel_running)
                return "Paused mission %s. Ask Clicker to resume it when you are ready." % entry["id"]
            if action in ("resume", "continue"):
                entry = autonomy.get(mid) if mid else None
                if entry is None:
                    paused = [m for m in autonomy.list_missions() if m.get("status") == "paused"]
                    entry = paused[-1] if paused else None
                if not entry:
                    return "No paused mission to resume."
                if entry.get("status") in ("done", "stopped", "blocked"):
                    return "Mission %s is %s. Start a new mission instead." % (entry["id"], entry.get("status"))
                autonomy.update(entry["id"], status="active")
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "begin_mission"):
                    hook_app.post(lambda m=entry["id"]: hook_app.begin_mission(m))
                    return "Resumed mission %s: %s. It runs by itself after this answer." % (entry["id"], entry.get("goal", "")[:120])
                return "Resumed mission %s. Ask Clicker to continue if it does not start." % entry["id"]
            if action in ("stop", "cancel"):
                entry = autonomy.get(mid) if mid else autonomy.active_mission()
                if not entry:
                    return "No mission to stop."
                if hook_app is not None and hasattr(hook_app, "post") and hasattr(hook_app, "stop_mission"):
                    hook_app.post(lambda m=entry["id"]: hook_app.stop_mission(m))
                else:
                    autonomy.set_status(entry["id"], "stopped", "Stopped by the user.")
                return "Stopped mission %s." % entry["id"]
            return "Unknown mission action '%s'. Use start, list, status, pause, resume or stop." % action
        if name == "phone_assistant":
            app_obj = getattr(hooks, "app", None) if hooks is not None else None
            phone_srv = getattr(app_obj, "phone", None) if app_obj is not None else None
            if phone_srv is None or not hasattr(phone_srv, "phone_command"):
                return ("The phone remote is off. Turn on the phone port in Clicker Settings, then open the Clicker Android app "
                        "on the phone and connect it to this PC.")
            action = str(args.get("action") or "status").strip().lower()
            params = {}
            for key in ("app", "name", "target", "panel", "x", "y", "x1", "y1", "x2", "y2", "ms"):
                if args.get(key) is not None:
                    params[key] = args.get(key)
            timeout = args.get("timeout") or 25
            return phone_srv.phone_command(action, params, timeout=timeout)
        if name == "github_repo":
            if not cfg.get("allow_commands", True):
                return "Running commands is turned off in Clicker settings. Ask the user to turn it on to use GitHub."
            from . import github_tools

            def ask_github(message):
                if hooks is not None and hasattr(hooks, "confirm"):
                    return bool(hooks.confirm(message))
                return False

            return github_tools.github_tool(
                args.get("action", "status"), folder=args.get("folder", ""), repo=args.get("repo", ""),
                visibility=args.get("visibility", "private"), message=args.get("message", ""),
                description=args.get("description", ""), branch=args.get("branch", "main"),
                confirm=ask_github, title=args.get("title", ""),
            )
        if name == "get_repo":
            return coding.get_repo(args.get("url", ""), args.get("folder"), args.get("branch"), root=output_dir("projects", cfg))
        if name == "export_game":
            return export_mod.export_game(_resolve(args.get("folder")), args.get("target", "web"), args.get("accent", "#3b82f6"))
        if name == "zip_folder":
            folder = _resolve(args.get("folder"))
            zip_path = str(_resolve(args["zip_path"])) if args.get("zip_path") else None
            saved, size = share_mod.zip_folder(folder, zip_path)
            return ("Created the zip file %s (%.1f KB). You can send it to any PC, or use share_folder "
                    "to give a link for phones." % (saved, size / 1024.0))
        if name == "share_folder":
            folder = _resolve(args.get("folder"))
            try:
                port = int(args.get("port") or 8000)
            except (TypeError, ValueError):
                port = 8000
            lan = bool(args.get("lan", True))
            info = share_mod.share_folder(folder, port=port, lan=lan)
            qr_path = ""
            try:
                qr_folder = Path(output_dir("pictures", cfg))
                qr_folder.mkdir(parents=True, exist_ok=True)
                qr_path = share_mod.make_qr(info["url"], str(qr_folder / ("share_qr_%d.png" % info["port"])))
            except Exception:
                qr_path = ""
            if args.get("open_browser", True):
                try:
                    webbrowser.open(info["url"])
                except Exception:
                    pass
            lines = ["Sharing %s" % info["folder"], "On this PC: " + info["url"]]
            if info["lan"]:
                lines.append("On a phone on the same Wi-Fi: open %s" % info["url"])
            else:
                lines.append("This PC only. Set lan to true to share with a phone on the same Wi-Fi.")
            lines.append("Download the whole folder as a zip: " + info["zip_url"])
            if qr_path:
                lines.append("QR code saved to %s (use open_file to show it)." % qr_path)
            lines.append("If a phone cannot open the link, allow Python through the Windows firewall for private networks. Stop the link with stop_share.")
            return "\n".join(lines)
        if name == "stop_share":
            folder = args.get("folder")
            stopped = share_mod.stop_share(_resolve(folder) if folder else None)
            return "Stopped %d share link(s)." % stopped
        return "Unknown tool: %s" % name
    except Exception as exc:
        return "Tool %s failed: %s" % (name, exc)
