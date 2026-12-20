"""Self check for Clicker. Run: python selfcheck.py"""

import base64
import json
import os
import socket
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from clicker import agent, ai, automation, config, hotkey, memory, prompt, screen  # noqa: E402

PASSED = []
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
BING_HTML = b"""<html><body><ol id="b_results">
<li class="b_algo"><h2><a href="https://example.com/page">Example <strong>Title</strong></a></h2>
<div class="b_caption"><p class="b_lineclamp2">This is the example snippet text.</p></div></li>
<li class="b_algo"><h2><a href="https://example.org/two">Second Result</a></h2>
<p>Second snippet here.</p></li>
</ol></body></html>"""
PAGE_HTML = b"""<html><head><title>Test Page</title><style>body{color:red}</style></head>
<body><script>var secret = 1;</script><h1>Hello world</h1><p>This is a test page about apples.</p></body></html>"""
GEO_JSON = json.dumps({"results": [{"name": "Testville", "country": "Testland", "latitude": 10.0, "longitude": 20.0}]}).encode()
FORECAST_JSON = json.dumps({
    "current": {"time": "2026-12-19T09:00", "temperature_2m": 10.5, "apparent_temperature": 9.0,
                "relative_humidity_2m": 80, "weather_code": 61, "wind_speed_10m": 12.0},
    "daily": {"temperature_2m_max": [12.0], "temperature_2m_min": [7.0], "precipitation_probability_max": [70]},
}).encode()


def check(name, condition, detail=""):
    if not condition:
        print("FAIL:", name, detail)
        raise SystemExit(1)
    PASSED.append(name)
    print("ok:", name)


class MockHandler(BaseHTTPRequestHandler):
    mode = "ok"
    answer = "Click Save to keep the file. [POINT:500,250:Save button] Then press Enter. [POINT:900,800:Enter key]"
    script = []
    last = {}
    requests = []
    image_data = TINY_PNG

    @classmethod
    def reset(cls):
        cls.mode = "ok"
        cls.script = []
        cls.last = {}
        cls.requests = []

    def log_message(self, *args):
        pass

    def _send(self, code, ctype, data):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/img"):
            self._send(200, "image/png", MockHandler.image_data)
        elif path.startswith("/search"):
            self._send(200, "text/html; charset=utf-8", BING_HTML)
        elif path.startswith("/page"):
            self._send(200, "text/html; charset=utf-8", PAGE_HTML)
        elif path.startswith("/geo"):
            self._send(200, "application/json", GEO_JSON)
        elif path.startswith("/forecast"):
            self._send(200, "application/json", FORECAST_JSON)
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        parsed = json.loads(body.decode("utf-8"))
        MockHandler.last = {"path": self.path, "headers": dict(self.headers), "body": parsed}
        MockHandler.requests.append(parsed)
        if MockHandler.mode == "error":
            self._send(401, "application/json", b'{"error":{"message":"bad api key"}}')
            return
        if MockHandler.script:
            message = MockHandler.script.pop(0)
        else:
            message = {"role": "assistant", "content": MockHandler.answer}
        out = json.dumps({"choices": [{"message": message}]}).encode("utf-8")
        self._send(200, "application/json", out)


def start_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class DummyHooks:
    def __init__(self):
        self.hidden = 0
        self.statuses = []
        self.narrated = []
        self.asks = []
        self.allow = True

    def cancelled(self):
        return False

    def paused(self):
        return False

    def annotate(self, marks):
        self.marks_drawn = list(marks)

    def capture(self):
        return b"\xff\xd8\xff\xe0shot", (1536, 864)

    def hide_ui(self):
        self.hidden += 1

    def status(self, text):
        self.statuses.append(text)

    def narrate(self, text):
        self.narrated.append(text)

    def confirm(self, message):
        self.asks.append(message)
        return self.allow


def test_parsing():
    raw = "Click Save. [POINT:500,250:Save button] Then press Enter. [POINT:1200,-5:Enter key]"
    text, points = prompt.split_response(raw)
    check("clean text removes tags", text == "Click Save. Then press Enter.", text)
    check("two points parsed", len(points) == 2, str(points))
    check("first point exact", points[0] == {"x": 500.0, "y": 250.0, "label": "Save button"}, str(points[0]))
    check("second point is clamped", points[1]["x"] == 1000.0 and points[1]["y"] == 0.0, str(points[1]))
    sx, sy = prompt.to_screen(500.0, 250.0, (0, 0, 1536, 864))
    check("to_screen single monitor", abs(sx - 768) < 0.01 and abs(sy - 216) < 0.01, (sx, sy))
    sx, sy = prompt.to_screen(250.0, 500.0, (100, 50, 1000, 500))
    check("to_screen offset monitor", abs(sx - 350) < 0.01 and abs(sy - 300) < 0.01, (sx, sy))
    check("speech text strips markdown", prompt.speech_text("**Bold** `code`\n- one\n- two") == "Bold code one two", prompt.speech_text("**Bold** `code`\n- one\n- two"))
    mods, vk = hotkey.parse_hotkey("ctrl+alt+space")
    check("hotkey parse", mods == 3 and vk == 0x20, (mods, vk))
    for bad in ("", "space", "ctrl+alt+nope", "ctrl"):
        try:
            hotkey.parse_hotkey(bad)
            check("bad hotkey rejected: %r" % bad, False)
        except ValueError:
            check("bad hotkey rejected: %r" % bad, True)
    codes = automation.parse_combo("ctrl+shift+s")
    check("combo parse", codes == [0x11, 0x10, 0x53], str(codes))
    check("media keys parse", automation.parse_combo("volumeup") == [0xAF] and automation.parse_combo("playpause") == [0xB3])
    try:
        automation.parse_combo("ctrl+nope")
        check("bad combo rejected", False)
    except ValueError:
        check("bad combo rejected", True)


def test_screen():
    jpeg, (width, height) = screen.capture_jpeg(1280)
    check("screenshot is jpeg", jpeg[:2] == b"\xff\xd8" and len(jpeg) > 1000, len(jpeg))
    check("screenshot width capped", 0 < width <= 1280, (width, height))
    vx, vy, vw, vh = screen.virtual_screen()
    check("virtual screen has size", vw > 0 and vh > 0, (vx, vy, vw, vh))
    monitors = screen.list_monitors()
    check("monitor list works", len(monitors) >= 1 and monitors[0]["width"] > 0 and monitors[0]["height"] > 0, str(monitors))


def test_memory_store():
    folder = tempfile.mkdtemp(prefix="clicker_mem_")
    path = os.path.join(folder, "memory.json")
    store = memory.MemoryStore(path)
    store.add_fact("My name is Sam")
    store.add_fact("My name is Sam")
    store.add_fact("I am building a robot game")
    check("facts dedupe", len(store.list_facts()) == 2, str(store.list_facts()))
    check("recall filters", store.list_facts("robot") == ["I am building a robot game"], str(store.list_facts("robot")))
    check("forget fact", store.forget_fact("name is sam") == "My name is Sam")

    base = datetime(2026, 12, 19, 15, 0, 0)
    daily_due = base + timedelta(minutes=10)
    daily = store.add_reminder("Send Alex the draft", daily_due.isoformat(), "daily")
    once = store.add_reminder("Call mom", (base - timedelta(minutes=5)).isoformat(), "none")
    routine = store.add_reminder("Morning news", (base - timedelta(minutes=1)).isoformat(), "weekdays",
                                 kind="routine", prompt="Sum up the tech news")
    fired = store.due_reminders(now=base)
    ids = sorted(e["id"] for e in fired)
    check("due reminders fire", ids == sorted([once["id"], routine["id"]]), str(ids))
    check("routine kind kept", any(e["kind"] == "routine" and e["prompt"] == "Sum up the tech news" for e in fired))
    remaining = store.list_reminders()
    rem_ids = sorted(r["id"] for r in remaining)
    check("one-time done, repeats stay", rem_ids == sorted([daily["id"], routine["id"]]), str(remaining))
    daily_item = [r for r in remaining if r["id"] == daily["id"]][0]
    routine_item = [r for r in remaining if r["id"] == routine["id"]][0]
    check("daily keeps its time", daily_item["due"] == daily_due.isoformat(), daily_item["due"])
    routine_next = datetime.fromisoformat(routine_item["due"])
    check("weekday routine skips the weekend", routine_next.weekday() < 5 and routine_next > base, routine_item["due"])
    fired2 = store.due_reminders(now=daily_due)
    check("daily fires on its time", len(fired2) == 1 and fired2[0]["id"] == daily["id"], str(fired2))
    after = store.list_reminders()
    daily_after = [r for r in after if r["id"] == daily["id"]][0]
    check("daily moved to next day", daily_after["due"] == (daily_due + timedelta(days=1)).isoformat(), daily_after["due"])
    check("repeat parse", memory.parse_repeat("every 30 minutes") == "every 30 minutes")
    try:
        memory.parse_repeat("sometimes")
        check("bad repeat rejected", False)
    except ValueError:
        check("bad repeat rejected", True)
    try:
        memory.parse_due("tomorrow")
        check("bad due rejected", False)
    except ValueError:
        check("bad due rejected", True)

    store.add_skill("Save a note", "1. Open Notepad. 2. Type the note. 3. Save to Desktop.")
    store.add_skill("Save a note", "1. Open Notepad. 2. Type the note. 3. Save to Desktop as note.txt.")
    check("skills update on same name", len(store.list_skills()) == 1 and "note.txt" in store.list_skills()[0]["steps"], str(store.list_skills()))
    check("get skill", store.get_skill("save a note") is not None)
    check("delete skill", store.delete_skill("Save a note") == "Save a note" and store.list_skills() == [])

    store.add_history("hello", "hi there")
    reloaded = memory.MemoryStore(path)
    check("memory saved to disk", len(reloaded.snapshot()["history"]) == 1 and reloaded.snapshot()["facts"][0]["text"] == "I am building a robot game")
    try:
        os.remove(path)
        os.rmdir(folder)
    except OSError:
        pass


def test_ai_mock():
    MockHandler.reset()
    server = start_server()
    port = server.server_address[1]
    try:
        cfg = {
            "provider": "custom", "api_key": "sk-test",
            "base_url": "http://127.0.0.1:%d/v1" % port,
            "model": "mock-vision", "max_tokens": 300,
        }
        fake_jpeg = b"\xff\xd8\xff\xe0fakejpegdata"
        raw = ai.ask("Where is Save?", fake_jpeg, cfg, history=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}])
        text, points = prompt.split_response(raw)
        check("mock answer text", text == "Click Save to keep the file. Then press Enter.", text)
        check("mock answer points", len(points) == 2 and points[0]["label"] == "Save button", str(points))
        last = MockHandler.last
        check("request path", last["path"] == "/v1/chat/completions", last["path"])
        check("auth header sent", last["headers"].get("Authorization") == "Bearer sk-test", str(last["headers"]))
        body = last["body"]
        check("model sent", body["model"] == "mock-vision", str(body.get("model")))
        check("max_tokens sent", body.get("max_tokens") == 300, str(body.get("max_tokens")))
        roles = [m["role"] for m in body["messages"]]
        check("message roles", roles == ["system", "user", "assistant", "user"], str(roles))
        user_content = body["messages"][-1]["content"]
        check("screenshot attached", isinstance(user_content, list) and user_content[0]["type"] == "image_url" and user_content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,"), str(user_content)[:120])
        check("question attached", user_content[1] == {"type": "text", "text": "Where is Save?"}, str(user_content[1]))

        ai.ask("Hello", None, cfg)
        check("text-only user message", MockHandler.last["body"]["messages"][-1]["content"] == "Hello")

        MockHandler.mode = "error"
        try:
            ai.ask("Hello", None, cfg)
            check("401 raises AIError", False)
        except ai.AIError as exc:
            check("401 raises AIError", "API key" in str(exc), str(exc))
        MockHandler.mode = "ok"

        orig_local_avail = ai.local_stt_available
        ai.local_stt_available = lambda cfg=None: False
        try:
            try:
                ai.transcribe(b"RIFFfake", cfg)
                check("transcribe needs Gemini", False)
            except ai.AIError as exc:
                check("transcribe needs Gemini", "Gemini" in str(exc), str(exc))
        finally:
            ai.local_stt_available = orig_local_avail

        orig_ws_avail = ai._windows_speech_available
        orig_has_fw = ai._has_faster_whisper
        orig_whisper_cli = ai._whisper_cli
        orig_win_transcribe = ai._transcribe_windows
        ai._windows_speech_available = lambda: True
        ai._has_faster_whisper = lambda: False
        ai._whisper_cli = lambda: ""
        ai._transcribe_windows = lambda wav, cfg=None: "windows words"
        try:
            check("windows speech offers free voice input", ai.local_stt_available({}))
            check("windows speech transcribes without a key", ai.transcribe_local(b"RIFFwav", {}) == "windows words")
        finally:
            ai._windows_speech_available = orig_ws_avail
            ai._has_faster_whisper = orig_has_fw
            ai._whisper_cli = orig_whisper_cli
            ai._transcribe_windows = orig_win_transcribe

        gcfg = dict(cfg)
        gcfg["base_url"] = "https://generativelanguage.googleapis.com/v1beta/openai/"
        original_post = ai._post
        captured = {}

        def fake_post(url, payload, headers, timeout=120):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {"candidates": [{"content": {"parts": [{"text": "open the settings"}]}}]}

        ai._post = fake_post
        try:
            heard = ai.transcribe(b"RIFFfakewav", gcfg)
        finally:
            ai._post = original_post
        check("transcribe returns text", heard == "open the settings", heard)
        check("transcribe uses native url", captured["url"].endswith("/v1beta/models/mock-vision:generateContent"), captured["url"])
        check("transcribe sends key header", captured["headers"].get("x-goog-api-key") == "sk-test", str(captured["headers"]))
        parts = captured["payload"]["contents"][0]["parts"]
        check("transcribe sends wav audio", parts[0]["inline_data"]["mime_type"] == "audio/wav", str(parts[0])[:80])
    finally:
        server.shutdown()
        server.server_close()


def test_agent_loop():
    MockHandler.reset()
    folder = tempfile.mkdtemp(prefix="clicker_agent_")
    target = os.path.join(folder, "hello.py")
    server = start_server()
    port = server.server_address[1]
    store_dir = tempfile.mkdtemp(prefix="clicker_store_")
    old_mem = os.environ.get("CLICKER_MEMORY")
    os.environ["CLICKER_MEMORY"] = os.path.join(store_dir, "memory.json")
    memory.reset_store()
    try:
        cfg = {
            "provider": "custom", "api_key": "sk-test",
            "base_url": "http://127.0.0.1:%d/v1" % port,
            "model": "mock-model", "max_tokens": 500, "max_steps": 4,
            "allow_control": True, "allow_files": True, "allow_commands": True, "ask_commands": False,
            "persona": "jarvis",
            "custom_instructions": "Always answer like a pirate.",
        }
        app_store = memory.MemoryStore(os.path.join(store_dir, "app_memory.json"))
        for _ in range(50):
            app_store.bump_talks()
        app_store.add_skill("Tidy desktop", "1. Look at the desktop. 2. Group icons.")
        MockHandler.script = [
            {
                "role": "assistant",
                "content": "Writing the file now.",
                "tool_calls": [{
                    "id": "call_1", "type": "function",
                    "function": {"name": "write_file", "arguments": json.dumps({"path": target, "content": "print('hi')\n"})},
                }],
            },
            {"role": "assistant", "content": "I wrote the file to the test folder."},
        ]
        hooks = DummyHooks()
        hooks.store = app_store
        result = agent.run("Make a file called hello.py", cfg, [], hooks)
        check("agent final answer", result == "I wrote the file to the test folder.", result)
        check("agent wrote file", os.path.isfile(target) and open(target, encoding="utf-8").read() == "print('hi')\n")
        check("agent narrated before tool", hooks.narrated == ["Writing the file now."], str(hooks.narrated))
        check("agent hid ui before tool", hooks.hidden == 1, str(hooks.hidden))
        check("agent sent tools", bool(MockHandler.requests[0].get("tools")), "no tools in request")
        tool_names = [t["function"]["name"] for t in MockHandler.requests[0]["tools"]]
        for needed in ("move_mouse", "click", "type_text", "press_key", "write_file", "run_command", "create_image",
                       "add_reminder", "add_routine", "remember", "web_search", "open_webpage", "get_weather", "bluetooth_audio",
                       "get_clipboard", "set_clipboard", "take_screenshot", "list_windows", "focus_window",
                       "close_window", "lock_screen", "search_files", "make_folder", "copy_file", "move_file",
                       "rename_file", "create_project", "drag_mouse",
                       "delete_file", "system_info", "list_monitors", "save_skill", "get_skill",
                       "make_game", "create_3d_model", "make_design", "annotate_screen", "zip_folder", "share_folder", "stop_share",
                       "replace_in_file", "search_in_files", "project_overview", "test_project", "game_design_doc",
                       "show_numbers", "click_number", "get_repo", "github_repo", "mission", "export_game", "streamer_coach", "edit_image", "find_tutorials", "remake_game",
                       "accounts", "gmail", "add_routine", "run_task", "get_task_result"):
            check("tool offered: " + needed, needed in tool_names, str(tool_names))
        second = MockHandler.requests[1]["messages"]
        roles = [m["role"] for m in second]
        check("agent replay order", roles == ["system", "user", "assistant", "tool", "user"], str(roles))
        check("custom instructions sent", "like a pirate" in second[0]["content"])
        check("persona in system prompt", "You are Jarvis" in second[0]["content"])
        check("saved skill sent", "Tidy desktop" in second[0]["content"])
        check("friendship prompt uses app store", "talks so far: 50" in second[0]["content"]
              and "close, old friends" in second[0]["content"] and memory.get_store().talks() == 0,
              second[0]["content"][-500:])
        tool_msg = [m for m in second if m["role"] == "tool"][0]
        check("tool result sent back", tool_msg["tool_call_id"] == "call_1" and "Wrote" in tool_msg["content"], str(tool_msg))
        check("new screenshot sent", isinstance(second[-1]["content"], list) and second[-1]["content"][0]["type"] == "image_url")
        check("current time in system prompt", "Current local date and time" in second[0]["content"])
    finally:
        server.shutdown()
        server.server_close()
        if old_mem is None:
            os.environ.pop("CLICKER_MEMORY", None)
        else:
            os.environ["CLICKER_MEMORY"] = old_mem
        memory.reset_store()
        try:
            for name in os.listdir(folder):
                os.remove(os.path.join(folder, name))
            os.rmdir(folder)
            for name in os.listdir(store_dir):
                os.remove(os.path.join(store_dir, name))
            os.rmdir(store_dir)
        except OSError:
            pass


def test_tools():
    from clicker import tools

    MockHandler.reset()
    server = start_server()
    port = server.server_address[1]
    folder = tempfile.mkdtemp(prefix="clicker_tools_")
    store_dir = tempfile.mkdtemp(prefix="clicker_store2_")
    old_mem = os.environ.get("CLICKER_MEMORY")
    os.environ["CLICKER_MEMORY"] = os.path.join(store_dir, "memory.json")
    memory.reset_store()
    try:
        cfg = {
            "provider": "custom", "allow_control": True, "allow_files": True,
            "allow_commands": True, "ask_commands": True,
            "image_endpoint": "http://127.0.0.1:%d/img" % port,
            "search_endpoint": "http://127.0.0.1:%d/search" % port,
            "weather_geo_endpoint": "http://127.0.0.1:%d/geo" % port,
            "weather_api_endpoint": "http://127.0.0.1:%d/forecast" % port,
        }
        hooks = DummyHooks()
        text_file = os.path.join(folder, "notes.txt")
        out = tools.execute_tool("write_file", {"path": text_file, "content": "hello world"}, cfg, hooks)
        check("write_file tool", "Wrote 11 characters" in out and open(text_file, encoding="utf-8").read() == "hello world", out)
        out = tools.execute_tool("read_file", {"path": text_file}, cfg, hooks)
        check("read_file tool", out == "hello world", out)
        out = tools.execute_tool("list_files", {"path": folder}, cfg, hooks)
        check("list_files tool", "notes.txt" in out, out)

        os.makedirs(os.path.join(folder, "sub"))
        with open(os.path.join(folder, "sub", "findme.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        out = tools.execute_tool("search_files", {"pattern": "*.py", "path": folder}, cfg, hooks)
        check("search_files finds file", "findme.py" in out, out)
        out = tools.execute_tool("make_folder", {"path": os.path.join(folder, "made")}, cfg, hooks)
        check("make_folder works", os.path.isdir(os.path.join(folder, "made")), out)
        out = tools.execute_tool("copy_file", {"source": text_file, "destination": os.path.join(folder, "made")}, cfg, hooks)
        copied = os.path.join(folder, "made", "notes.txt")
        check("copy_file works", os.path.isfile(copied), out)
        out = tools.execute_tool("move_file", {"source": copied, "destination": os.path.join(folder, "moved.txt")}, cfg, hooks)
        moved = os.path.join(folder, "moved.txt")
        check("move_file works", os.path.isfile(moved) and not os.path.exists(copied), out)
        hooks.allow = False
        out = tools.execute_tool("delete_file", {"path": moved}, cfg, hooks)
        check("delete_file asks first and respects no", "did not allow" in out and os.path.isfile(moved), out)
        hooks.allow = True
        out = tools.execute_tool("delete_file", {"path": moved}, cfg, hooks)
        check("delete_file deletes after yes", not os.path.exists(moved), out)
        out = tools.execute_tool("delete_file", {"path": "C:\\Windows"}, cfg, hooks)
        check("delete_file blocks system folders", out.startswith("Blocked for safety"), out)
        hooks.asks.clear()

        out = tools.execute_tool("run_command", {"command": "Write-Output clicker-ok"}, cfg, hooks)
        check("run_command works", "clicker-ok" in out, out)
        check("run_command asked first", len(hooks.asks) == 1 and "Write-Output clicker-ok" in hooks.asks[0], str(hooks.asks))
        out = tools.execute_tool("run_command", {"command": "Remove-Item -Recurse -Force C:\\"}, cfg, hooks)
        check("dangerous command blocked", out.startswith("Blocked for safety"), out)
        check("blocked command did not ask", len(hooks.asks) == 1, str(hooks.asks))

        out = tools.execute_tool("create_image", {"prompt": "a red apple", "path": os.path.join(folder, "apple")}, cfg, hooks)
        saved = os.path.join(folder, "apple.png")
        check("create_image saves png", os.path.isfile(saved) and open(saved, "rb").read() == TINY_PNG, out)
        check("create_image returns path", saved in out, out)

        shot = os.path.join(folder, "shot")
        out = tools.execute_tool("take_screenshot", {"path": shot}, cfg, hooks)
        shot_path = os.path.join(folder, "shot.png")
        check("take_screenshot saves png", os.path.isfile(shot_path) and open(shot_path, "rb").read()[:8] == b"\x89PNG\r\n\x1a\n", out)

        out = tools.execute_tool("list_monitors", {}, cfg, hooks)
        check("list_monitors tool", "Monitors:" in out and "Screen 1" in out, out)
        out = tools.execute_tool("system_info", {}, cfg, hooks)
        check("system_info tool", "Local time" in out and "CPU cores" in out, out)
        windows = automation.list_windows()
        check("list_windows callable", isinstance(windows, list))
        out = tools.execute_tool("focus_window", {"title": "no-such-window-xyz-123"}, cfg, hooks)
        check("focus_window handles missing window", "No open window" in out, out)

        before = automation.get_clipboard()
        out = tools.execute_tool("set_clipboard", {"text": "clicker clip test"}, cfg, hooks)
        got = tools.execute_tool("get_clipboard", {}, cfg, hooks)
        check("clipboard set and get", "clicker clip test" in got, got)
        automation.set_clipboard(before or "")

        out = tools.execute_tool("web_search", {"query": "example test"}, cfg, hooks)
        check("web_search parses results", "Example Title" in out and "https://example.com/page" in out and "example snippet" in out, out)
        out = tools.execute_tool("find_tutorials", {"topic": "cook eggs", "kind": "video"}, cfg, hooks)
        check("find_tutorials searches videos", "Tutorial search for: cook eggs" in out and "https://example.com/page" in out
              and "site:youtube.com" in out.splitlines()[1] if len(out.splitlines()) > 1 else False, out)
        _ed_dir = tempfile.mkdtemp(prefix="clicker_edit_")
        try:
            from PIL import Image as _Image
            _src = os.path.join(_ed_dir, "src.png")
            _Image.new("RGB", (200, 100), (40, 90, 160)).save(_src)
            out = tools.execute_tool("edit_image", {"image_path": _src, "action": "square", "width": 64}, cfg, hooks)
            _sq = os.path.join(_ed_dir, "src_square.png")
            out2 = tools.execute_tool("edit_image", {"image_path": _src, "action": "caption", "text": "Hello stream", "output_path": os.path.join(_ed_dir, "cap.jpg")}, cfg, hooks)
            out3 = tools.execute_tool("edit_image", {"image_path": _src, "action": "sepia", "output_path": os.path.join(_ed_dir, "sep.png")}, cfg, hooks)
            check("edit_image edits and saves", os.path.isfile(_sq) and _Image.open(_sq).size == (64, 64)
                  and os.path.isfile(os.path.join(_ed_dir, "cap.jpg")) and "saved" in out and "saved" in out2 and "saved" in out3,
                  out + " | " + out2 + " | " + out3)
        except Exception as exc:
            check("edit_image edits and saves", False, repr(exc))
        out = tools.execute_tool("open_webpage", {"url": "http://127.0.0.1:%d/page" % port}, cfg, hooks)
        check("open_webpage reads text", "Hello world" in out and "apples" in out and "secret" not in out and "Test Page" in out, out)
        out = tools.execute_tool("get_weather", {"city": "Testville"}, cfg, hooks)
        check("get_weather returns summary", "Testville" in out and "10.5" in out and "rain" in out, out)

        out = tools.execute_tool("add_reminder", {"text": "Send the draft", "due": "2026-12-20 15:00", "repeat": "daily"}, cfg, hooks)
        check("add_reminder tool", "Added reminder" in out and "2026-12-20 15:00" in out, out)
        out = tools.execute_tool("add_routine", {"prompt": "Sum up my notes", "due": "2026-12-20 08:00", "repeat": "weekdays"}, cfg, hooks)
        check("add_routine tool", "Added scheduled task" in out, out)
        out = tools.execute_tool("list_reminders", {}, cfg, hooks)
        check("list_reminders tool", "Send the draft" in out and "Sum up my notes" in out, out)
        out = tools.execute_tool("remember", {"text": "My favorite color is blue"}, cfg, hooks)
        check("remember tool", "Saved to memory" in out, out)
        out = tools.execute_tool("recall", {"query": "color"}, cfg, hooks)
        check("recall tool", "blue" in out, out)
        out = tools.execute_tool("forget", {"text": "favorite color is blue"}, cfg, hooks)
        check("forget tool", "Forgot" in out, out)

        marks = [{"type": "circle", "x": 500, "y": 500, "label": "Here"}, {"type": "arrow", "x1": 200, "y1": 200, "x2": 500, "y2": 500}]
        out = tools.execute_tool("annotate_screen", {"marks": marks}, cfg, hooks)
        check("annotate_screen tool", "Drew 2 marks" in out and len(getattr(hooks, "marks_drawn", [])) == 2, out)

        game_dir = os.path.join(folder, "mygame")
        out = tools.execute_tool("make_game", {"kind": "platformer", "folder": game_dir, "title": "Test Quest", "accent": "#22c55e"}, cfg, hooks)
        index_html = open(os.path.join(game_dir, "index.html"), encoding="utf-8").read()
        levels_js = open(os.path.join(game_dir, "levels.js"), encoding="utf-8").read()
        check("make_game writes files", "Test Quest" in index_html and "CLICKER_LEVELS" in levels_js and os.path.isfile(os.path.join(game_dir, "README.txt")), out)
        check("make_game levels valid", "#22c55e" in index_html and len(json.loads(levels_js.split("=", 1)[1].strip().rstrip(";"))) == 3)
        expected_levels = {"shooter": 3, "3d_collect": 3, "breakout": 3, "runner": 3, "memory": 3, "retro": 3, "racer": 3}
        for kind in expected_levels:
            gd = os.path.join(folder, kind)
            out = tools.execute_tool("make_game", {"kind": kind, "folder": gd}, cfg, hooks)
            lv = open(os.path.join(gd, "levels.js"), encoding="utf-8").read()
            parsed = json.loads(lv.split("=", 1)[1].strip().rstrip(";"))
            check("make_game " + kind, os.path.isfile(os.path.join(gd, "index.html")) and "CLICKER_LEVELS" in lv and len(parsed) == expected_levels[kind] and "__ACCENT__" not in open(os.path.join(gd, "index.html"), encoding="utf-8").read(), out)
        mem_levels = json.loads(open(os.path.join(folder, "memory", "levels.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
        check("memory levels have even card counts", all((l["cols"] * l["rows"]) % 2 == 0 for l in mem_levels))

        design_cases = ("poster", "card", "landing", "logo")
        for kind in design_cases:
            dd = os.path.join(folder, "design_" + kind)
            out = tools.execute_tool("make_design", {"kind": kind, "folder": dd, "title": "Star Night", "subtitle": "Live in June", "accent": "#fb923c", "text": "Line one\nLine two", "open_after": False}, cfg, hooks)
            page = open(os.path.join(dd, "index.html"), encoding="utf-8").read()
            ok = "Star Night" in page and "#fb923c" in page
            if kind == "logo":
                ok = ok and os.path.isfile(os.path.join(dd, "logo.svg")) and "<svg" in open(os.path.join(dd, "logo.svg"), encoding="utf-8").read()
            check("make_design " + kind, ok, out)
        out = tools.execute_tool("make_design", {"kind": "sculpture", "folder": folder}, cfg, hooks)
        check("make_design rejects bad kind", "Unknown tool" in out or "failed" in out.lower(), out)

        code_dir = os.path.join(folder, "project")
        os.makedirs(code_dir)
        src = os.path.join(code_dir, "app.py")
        open(src, "w", encoding="utf-8").write("def add(a, b):\n    return a + b\n\nif __name__ == \"__main__\":\n    print(add(1, 2))\n")
        open(os.path.join(code_dir, "game.js"), "w", encoding="utf-8").write("function jump() { return 1; }\n")
        out = tools.execute_tool("replace_in_file", {"path": src, "find": "return a + b", "replace": "return b + a"}, cfg, hooks)
        check("replace_in_file changes text", "Changed 1 place" in out and "return b + a" in open(src, encoding="utf-8").read(), out)
        open(src, "w", encoding="utf-8").write("x = 1\ny = 1\n")
        out = tools.execute_tool("replace_in_file", {"path": src, "find": "= 1", "replace": "= 2"}, cfg, hooks)
        check("replace_in_file refuses unclear match", "appears 2 times" in out and "= 1" in open(src, encoding="utf-8").read(), out)
        out = tools.execute_tool("replace_in_file", {"path": src, "find": "= 1", "replace": "= 2", "all": True}, cfg, hooks)
        check("replace_in_file all", "Changed 2 places" in out and open(src, encoding="utf-8").read().count("= 2") == 2, out)
        out = tools.execute_tool("replace_in_file", {"path": src, "find": "nope", "replace": "x"}, cfg, hooks)
        check("replace_in_file missing text", "not in" in out, out)
        open(src, "w", encoding="utf-8").write("def add(a, b):\n    return a + b\n\nif __name__ == \"__main__\":\n    print(add(1, 2))\n")
        out = tools.execute_tool("search_in_files", {"folder": code_dir, "query": "def add"}, cfg, hooks)
        check("search_in_files finds code", "app.py:1" in out, out)
        out = tools.execute_tool("search_in_files", {"folder": code_dir, "query": "zzz_not_here"}, cfg, hooks)
        check("search_in_files reports no match", "No matches" in out, out)
        out = tools.execute_tool("project_overview", {"path": code_dir}, cfg, hooks)
        check("project_overview maps project", "Python" in out and "app.py" in out and "game.js" in out and "Files found: 2" in out, out)
        open(os.path.join(code_dir, "test_math.py"), "w", encoding="utf-8").write("import unittest\nfrom app import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n")
        out = tools.execute_tool("test_project", {"folder": code_dir}, cfg, hooks)
        check("test_project passes a good project", "Python syntax: OK" in out and "Result: ALL CHECKS PASSED" in out and "passed" in out, out)
        bad_dir = os.path.join(folder, "broken")
        os.makedirs(bad_dir)
        open(os.path.join(bad_dir, "broken.py"), "w", encoding="utf-8").write("def oops(:\n    pass\n")
        open(os.path.join(bad_dir, "broken.js"), "w", encoding="utf-8").write("function oops( {\n")
        open(os.path.join(bad_dir, "bad.json"), "w", encoding="utf-8").write("{nope")
        out = tools.execute_tool("test_project", {"folder": bad_dir}, cfg, hooks)
        check("test_project catches errors", "Python syntax: FAIL" in out and "JSON: FAIL" in out and "Result: SOME CHECKS FAILED" in out, out)
        out = tools.execute_tool("test_project", {"folder": code_dir, "run_tests": False}, cfg, hooks)
        check("test_project can skip tests", "Tests: skipped" in out and "Result: ALL CHECKS PASSED" in out, out)
        doc_dir = os.path.join(folder, "doc_game")
        out = tools.execute_tool("game_design_doc", {"title": "Moon Cat", "idea": "a cat astronaut who jumps across low-gravity platforms to reach the flag", "folder": doc_dir}, cfg, hooks)
        doc_path = os.path.join(doc_dir, "GAME_DESIGN.md")
        doc = open(doc_path, encoding="utf-8").read() if os.path.isfile(doc_path) else ""
        check("game_design_doc writes plan", "Moon Cat" in doc and "cat astronaut" in doc and "Build plan" in doc and "platformer" in out, out)

        from clicker import localcmd, personas, automation as auto_mod, coding as coding_mod, config as config_mod
        check("persona default in config", config_mod.default_config().get("persona") == "jarvis")
        check("personas exist", {"clicker", "jarvis", "friday"}.issubset(set(personas.PERSONAS)))
        check("anime personas", all(p in personas.PERSONAS for p in ("sakura", "yuki", "mika", "kenji"))
              and "anime" in personas.PERSONAS["sakura"]["prompt"].lower() or "anime" in personas.PERSONAS["sakura"]["label"].lower()
              and personas.edge_voice({"persona": "sakura"}) == "en-GB-MaisieNeural"
              and personas.edge_voice({"persona": "mika"}) == "en-US-AnaNeural")
        check("big voice library", all(k in personas.EDGE_FOR_KEY for k in ("ryan", "thomas", "oliver", "sonia", "libby", "maisie", "hollie", "natasha", "william", "nanami", "keita", "ana"))
              and "British woman - Sonia" in personas.EDGE_VOICE_CHOICES.values()
              and "Australian woman - Natasha" in personas.EDGE_VOICE_CHOICES.values()
              and "Australian man - William" in personas.EDGE_VOICE_CHOICES.values()
              and "Anime girl - Nanami (Japanese accent)" in personas.EDGE_VOICE_CHOICES.values()
              and len(personas.EDGE_FOR_KEY) >= 25)
        check("persona prompts differ", "You are Jarvis" in personas.persona_prompt({"persona": "jarvis"})
              and "You are Friday" in personas.persona_prompt({"persona": "friday"})
              and personas.persona_name({"persona": "friday"}) == "Friday" and personas.persona_name({}) == "Jarvis")
        check("persona voices", "Zira" in personas.voice_prefer({"persona": "friday"})
              and "George" in personas.voice_prefer({"persona": "jarvis"}) and "Ryan" in personas.voice_prefer({"persona": "clicker"}))
        check("persona british edge voices", personas.edge_voice({}) == "en-GB-RyanNeural"
              and personas.edge_voice({"persona": "friday"}) == "en-GB-SoniaNeural"
              and personas.edge_voice({"voice": "oliver"}) == "en-GB-OliverNeural"
              and personas.edge_voice({"voice": "sonia"}) == "en-GB-SoniaNeural"
              and personas.edge_voice({"voice": "windows"}) is None
              and "British woman - Sonia" in personas.EDGE_VOICE_CHOICES.values())
        check("unknown persona falls back", personas.persona_name({"persona": "martian"}) == "Jarvis")
        from clicker import theme
        check("color themes available", all(k in theme.PALETTES for k in ("clicker", "cyan", "blue", "green", "purple", "pink", "red", "orange", "gold", "teal", "ice", "rainbow"))
              and len(theme.PALETTES) >= 30
              and theme.DEFAULT == "clicker" and theme.key_for({"accent": "purple"}) == "purple"
              and theme.key_for({"accent": "bogus"}) == "clicker"
              and theme.palette("green")["core"] == "#34d399")
        old_pal = theme.palette()
        theme.set_accent("orange")
        check("theme switch works", theme.palette()["core"] == "#fb923c")
        theme.set_accent("cyan")
        check("friendship grows with talks", "just getting to know" in personas.friendship_prompt(0)
              and "good friends" in personas.friendship_prompt(12)
              and "close, old friends" in personas.friendship_prompt(50)
              and "Friendship level" in personas.persona_prompt({"persona": "jarvis"})
              and "Never guess" in personas.friendship_prompt(1))
        _fs_dir = tempfile.mkdtemp(prefix="clicker_friend_")
        _friend_store = memory.MemoryStore(os.path.join(_fs_dir, "a.json"))
        for _ in range(15):
            _friend_store.bump_talks()
        _other_store = memory.MemoryStore(os.path.join(_fs_dir, "b.json"))
        _before = memory.get_store().talks()
        check("friendship uses given store", "talks so far: 15" in personas.friendship_prompt(store=_friend_store)
              and "good friends" in personas.persona_prompt({"persona": "jarvis"}, store=_friend_store)
              and "just getting to know" in personas.friendship_prompt(store=_other_store)
              and memory.get_store().talks() == _before,
              personas.friendship_prompt(store=_friend_store)[:120])
        import tempfile as _tempfile
        from clicker.memory import MemoryStore as _MemoryStore
        _mem_path = os.path.join(_tempfile.mkdtemp(prefix="clicker_mem_"), "memory.json")
        _store = _MemoryStore(_mem_path)
        _store.bump_talks()
        _store.bump_talks()
        check("talks counter saves", _store.talks() == 2 and _MemoryStore(_mem_path).talks() == 2
              and _MemoryStore(_mem_path).snapshot().get("profile", {}).get("talks") == 2)
        from clicker import phone as _phone
        check("phone app call mode", all(s in _phone.PHONE_PAGE for s in ("callOverlay", "Call Jarvis", "jarvisBtn", "clickerHeard", "clickerSpokeDone", "callHearYou", "Hang up", "Change PC"))
              and "Free voice call over your Wi-Fi" in _phone.PHONE_PAGE)
        check("phone speech does not end a reply early", "Android.speak(text)" in _phone.PHONE_PAGE
              and "Android.stopSpeak(); Android.speak" not in _phone.PHONE_PAGE
              and "speakGen" in _phone.PHONE_PAGE and "!String(text || '').trim()" in _phone.PHONE_PAGE)
        from clicker import memory as _mem_mod
        _bad_store = memory.MemoryStore(os.path.join(_tempfile.mkdtemp(prefix="clicker_bad_mem_"), "memory.json"))
        _bad_store.data["profile"] = {"talks": "broken"}
        check("talks survive bad saved data", _bad_store.talks() == 0 and _bad_store.bump_talks() == 1
              and _bad_store.talks() == 1)
        check("negative talks use the first friendship level", "just getting to know" in personas.friendship_prompt(-5)
              and "just getting to know" in personas.friendship_prompt("bad"))
        check("phone day and schedule chips", "Plan my day" in _phone.PHONE_PAGE and "Stream schedule" in _phone.PHONE_PAGE
              and "Where did I leave off?" in _phone.PHONE_PAGE and "My schedule" in _phone.PHONE_PAGE)
        from clicker import artkit as _artkit
        check("art styles available", all(k in _artkit.STYLES for k in ("anime", "pixel_art", "cartoon", "3d_render", "watercolor", "cyberpunk", "fantasy", "logo", "voxel"))
              and "anime" in _artkit.style_prompt("anime") and _artkit.style_prompt("nope") == ""
              and _artkit.style_prompt("art") == "" and "pixel" in _artkit.style_prompt("pixel").lower()
              and "3D" in _artkit.style_prompt("3d") and _artkit.normalize_style("pixel") == "pixel_art")
        check("art theme words use whole words", _artkit.theme_palette("neon space cat") == list(_artkit.THEMES["neon"])
              and _artkit.theme_palette("nice") != list(_artkit.THEMES["ice"])
              and _artkit.theme_palette("cat game") != list(_artkit.THEMES["forest"])
              and _artkit.theme_palette("space", "#123456")[2] == "#123456"
              and _artkit.theme_palette("space", "red")[2] == _artkit.THEMES["space"][2])
        _art_dir = _tempfile.mkdtemp(prefix="clicker_art_")
        _art_report = _artkit.make_game_art(_art_dir, "neon space cat", "pixel_art", "#22d3ee", sprites=3, width=640, height=360)
        _art_names = ("background.png", "tile.png", "sprite_1.png", "sprite_2.png", "sprite_3.png",
                      "item_coin.png", "item_gem.png", "item_star.png", "coin.png", "icon.png")
        check("offline game art set", all(os.path.isfile(os.path.join(_art_dir, n)) and open(os.path.join(_art_dir, n), "rb").read(4) == b"\x89PNG" for n in _art_names)
              and "Made 10 unlimited offline art files" in _art_report)
        from PIL import Image as _Image
        check("offline art sizes", _Image.open(os.path.join(_art_dir, "background.png")).size == (640, 360)
              and _Image.open(os.path.join(_art_dir, "sprite_1.png")).mode == "RGBA"
              and _Image.open(os.path.join(_art_dir, "icon.png")).size == (512, 512)
              and "(background look; sprites and items are pixel art)" in _art_report)
        _fallback_dir = _tempfile.mkdtemp(prefix="clicker_art_fallback_")
        _fallback_report = _artkit.make_game_art(_fallback_dir, "ocean", "unknown-style", "", sprites=1, width="bad", height=300)
        check("offline art falls back safely", "style pixel_art" in _fallback_report
              and _Image.open(os.path.join(_fallback_dir, "background.png")).size == (1280, 300)
              and os.path.isfile(os.path.join(_fallback_dir, "sprite_1.png"))
              and not os.path.isfile(os.path.join(_fallback_dir, "sprite_2.png")))
        from clicker import tools as _tools
        _tool_specs = _tools.tool_schemas()
        _tool_names = [t["function"]["name"] for t in _tool_specs]
        _image_props = _tool_specs[_tool_names.index("create_image")]["function"]["parameters"]["properties"]
        _art_props = _tool_specs[_tool_names.index("make_game_art")]["function"]["parameters"]["properties"]
        check("tools list game art and image style", "make_game_art" in _tool_names and "make_game_art" in _tools.FILE_TOOLS
              and _image_props["style"].get("enum") == _artkit.style_names()
              and _art_props["style"].get("enum") == _artkit.style_names())
        check("art prompt rules", "make_game_art" in prompt.SYSTEM_PROMPT and "pixel_art" in prompt.SYSTEM_PROMPT
              and "sprites and items are always pixel art" in prompt.SYSTEM_PROMPT
              and "Add to Home screen" in prompt.SYSTEM_PROMPT and "never invent passwords" in prompt.SYSTEM_PROMPT.lower())

        fake_controls = [
            {"name": "Save", "type": "Button", "x": 790, "y": 518, "w": 90, "h": 36},
            {"name": "Cancel", "type": "Button", "x": 905, "y": 518, "w": 90, "h": 36},
        ]
        clicks = []
        orig_list, orig_click = auto_mod.list_controls, auto_mod.click
        auto_mod.list_controls = lambda limit=40: list(fake_controls)
        auto_mod.click = lambda x=None, y=None, button="left", double=False: clicks.append((x, y))
        try:
            hooks.marks_drawn = []
            out = tools.execute_tool("show_numbers", {}, cfg, hooks)
            check("show_numbers lists controls", "1. Button 'Save'" in out and "2. Button 'Cancel'" in out and "(x=" in out, out)
            check("show_numbers draws numbers", len(hooks.marks_drawn) == 2 and hooks.marks_drawn[0]["label"] == "1" and hooks.marks_drawn[1]["type"] == "circle", str(hooks.marks_drawn))
            out = tools.execute_tool("click_number", {"number": 2}, cfg, hooks)
            check("click_number clicks control", "Clicked 2: Button 'Cancel'" in out and clicks[-1] == (905, 518), out)
            out = tools.execute_tool("click_number", {"number": 9}, cfg, hooks)
            check("click_number rejects bad number", "No control number 9" in out, out)
            out = localcmd.try_local("show numbers", cfg, annotate=hooks.annotate)
            check("local show numbers", "1. Button 'Save'" in out and "click 2" in out, out)
            out = localcmd.try_local("click 1", cfg)
            check("local click number", "Clicked 1: Button 'Save'" in out and clicks[-1] == (790, 518), out)
        finally:
            auto_mod.list_controls, auto_mod.click = orig_list, orig_click
        out = localcmd.try_local("what time is it", cfg)
        check("local time command", bool(out) and out.startswith("It is "), str(out))
        out = localcmd.try_local("write me a poem about rain", cfg)
        check("local leaves hard tasks to the AI", out is None, str(out))
        out = localcmd.try_local("open notepad", {"allow_control": False})
        check("local respects the control switch", out is None, str(out))

        check("repo link parsing", coding_mod.repo_from_url("https://github.com/owner/my-repo") == ("owner", "my-repo")
              and coding_mod.repo_from_url("git@github.com:owner/my-repo.git") == ("owner", "my-repo")
              and coding_mod.repo_from_url("https://github.com/owner/my-repo/tree/dev/src") == ("owner", "my-repo")
              and coding_mod.repo_from_url("not a link") is None)
        import io as _io, zipfile as _zipfile
        buf = _io.BytesIO()
        with _zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("my-repo-main/index.html", "<title>Repo Game</title>")
            zf.writestr("my-repo-main/js/main.js", "console.log(1);\n")
        orig_dl, orig_get = coding_mod._download, coding_mod.get_repo
        repo_dir = os.path.join(folder, "repo_out")
        coding_mod._download = lambda url, timeout=90: buf.getvalue()
        try:
            out = tools.execute_tool("get_repo", {"url": "https://github.com/owner/my-repo", "folder": repo_dir}, cfg, hooks)
            check("get_repo extracts files", "Downloaded owner/my-repo" in out and os.path.isfile(os.path.join(repo_dir, "index.html"))
                  and os.path.isfile(os.path.join(repo_dir, "js", "main.js")), out)
        finally:
            coding_mod._download = orig_dl
        out = tools.execute_tool("get_repo", {"url": "hello"}, cfg, hooks)
        check("get_repo rejects bad link", "GitHub" in out, out)

        export_dir = os.path.join(folder, "runner")
        for target in ("web", "mobile", "pc", "console"):
            out = tools.execute_tool("export_game", {"folder": export_dir, "target": target, "accent": "#f472b6"}, cfg, hooks)
            ok = False
            if target == "mobile":
                mf = os.path.join(export_dir, "manifest.webmanifest")
                ok = ("Phone files ready" in out and os.path.isfile(mf) and "Zip file" in out
                      and json.loads(open(mf, encoding="utf-8").read())["start_url"] == "index.html"
                      and 'rel="manifest"' in open(os.path.join(export_dir, "index.html"), encoding="utf-8").read()
                      and os.path.isfile(os.path.join(export_dir, "icon.svg")))
            elif target == "pc":
                ok = "Play on PC.bat" in out and os.path.isfile(os.path.join(export_dir, "Play on PC.bat")) and "Zip file" in out
            elif target == "console":
                guide = os.path.join(export_dir, "PORTING_GUIDE.md")
                ok = os.path.isfile(guide) and "Retro consoles" in open(guide, encoding="utf-8").read()
            else:
                ok = "Zip file" in out
            check("export_game " + target, ok, out)
        out = tools.execute_tool("export_game", {"folder": export_dir, "target": "toaster"}, cfg, hooks)
        check("export_game rejects bad target", "Unknown target" in out, out)

        old_streamer = os.environ.get("CLICKER_STREAMER")
        streamer_file = os.path.join(folder, "streamer.json")
        os.environ["CLICKER_STREAMER"] = streamer_file
        try:
            from clicker import streamer as streamer_mod
            out = tools.execute_tool("streamer_coach", {"action": "save", "name": "Mia", "platform": "Twitch", "followers": 12,
                                                       "avg_viewers": 1, "games": "Minecraft", "goals": "reach 100 followers"}, cfg, hooks)
            check("streamer profile saves", "Saved your streamer profile" in out and os.path.isfile(streamer_file), out)
            out = tools.execute_tool("streamer_coach", {"action": "review"}, cfg, hooks)
            check("streamer honest review", "Mia" in out and "not that popular yet" in out and "7-day plan" in out and "Minecraft" in out, out)
            out = tools.execute_tool("streamer_coach", {"action": "quality"}, cfg, hooks)
            check("streamer quality tips", "Bitrate" in out and "NVENC" in out and "Noise Gate" in out, out)
            out = tools.execute_tool("streamer_coach", {"action": "setup"}, cfg, hooks)
            check("streamer setup guide", "OBS Studio" in out and "Restream" in out and "Desktop Audio" in out
                  and "Twitch" in out and "YouTube" in out, out)
            check("teacher prompt rules", "Help with anything and teach anything" in prompt.SYSTEM_PROMPT
                  and "find_tutorials" in prompt.SYSTEM_PROMPT and "edit_image" in prompt.SYSTEM_PROMPT)
            out = tools.execute_tool("streamer_coach", {"action": "ideas"}, cfg, hooks)
            check("streamer ideas", "Challenge run" in out and "Minecraft" in out, out)
            prompt_text = streamer_mod.profile_prompt()
            check("streamer profile reaches the AI", "Mia" in prompt_text and "Twitch" in prompt_text and "12" in prompt_text, prompt_text)
            check("streamer handles unknown numbers", "starts at zero" in streamer_mod._review({}), "")
            check("streamer panel text", "Who you are as a streamer" in streamer_mod.panel_text() and "Mia" in streamer_mod.panel_text())
        finally:
            if old_streamer is None:
                os.environ.pop("CLICKER_STREAMER", None)
            else:
                os.environ["CLICKER_STREAMER"] = old_streamer
        out = tools.execute_tool("make_game", {"kind": "unknown", "folder": folder}, cfg, hooks)
        check("make_game rejects bad kind", "Unknown tool" in out or "did not" in out.lower() or "failed" in out.lower(), out)

        model_dir = os.path.join(folder, "models")
        out = tools.execute_tool("create_3d_model", {"shape": "robot", "path": os.path.join(model_dir, "bot"), "size": 1.0}, cfg, hooks)
        obj_path = os.path.join(model_dir, "bot.obj")
        obj_text = open(obj_path, encoding="utf-8").read() if os.path.isfile(obj_path) else ""
        check("create_3d_model obj", "v " in obj_text and "f " in obj_text and "usemtl" in obj_text, out)
        check("create_3d_model files", os.path.isfile(os.path.join(model_dir, "bot.mtl")) and os.path.isfile(os.path.join(model_dir, "bot_preview.html")), out)
        check("create_3d_model colors", "newmtl" in open(os.path.join(model_dir, "bot.mtl"), encoding="utf-8").read())
        from clicker import model3d
        for shape in model3d.SHAPES:
            parts = model3d.build_model(shape, 1.0)
            ok = all(len(p["verts"]) >= 4 and len(p["faces"]) >= 4 for p in parts)
            check("3d shape builds: " + shape, ok and len(parts) >= 1)
        out = tools.execute_tool("create_3d_model", {"shape": "banana"}, cfg, hooks)
        check("create_3d_model rejects bad shape", "failed" in out.lower() or "do not know" in out.lower(), out)

        zip_path, size = __import__("clicker.share", fromlist=["zip_folder"]).zip_folder(game_dir)
        import zipfile
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
        check("zip_folder makes a zip", os.path.isfile(zip_path) and "index.html" in names and "levels.js" in names, str(names))
        out = tools.execute_tool("zip_folder", {"folder": game_dir}, cfg, hooks)
        check("zip_folder tool", "Created the zip file" in out, out)

        out = tools.execute_tool("share_folder", {"folder": game_dir, "port": 0, "lan": False, "open_browser": False}, cfg, hooks)
        check("share_folder gives a link", "http://127.0.0.1:" in out and "__download.zip" in out and "QR code" in out, out)
        import re as _re
        match = _re.search(r"http://127\.0\.0\.1:(\d+)/", out)
        if match:
            share_port = int(match.group(1))
            with urllib.request.urlopen("http://127.0.0.1:%d/" % share_port, timeout=5) as resp:
                page = resp.read().decode("utf-8", "replace")
            check("share serves the game page", "Test Quest" in page)
            with urllib.request.urlopen("http://127.0.0.1:%d/__download.zip" % share_port, timeout=10) as resp:
                zip_data = resp.read()
            check("share serves download zip", zip_data[:2] == b"PK" and len(zip_data) > 100)
        out = tools.execute_tool("stop_share", {}, cfg, hooks)
        check("stop_share stops links", "Stopped" in out, out)

        out = tools.execute_tool("save_skill", {"name": "Write a note", "steps": "1. Open Notepad. 2. Type. 3. Save."}, cfg, hooks)
        check("save_skill tool", "Saved skill" in out, out)
        out = tools.execute_tool("list_skills", {}, cfg, hooks)
        check("list_skills tool", "Write a note" in out, out)
        out = tools.execute_tool("get_skill", {"name": "write a note"}, cfg, hooks)
        check("get_skill tool", "Open Notepad" in out, out)
        out = tools.execute_tool("delete_skill", {"name": "Write a note"}, cfg, hooks)
        check("delete_skill tool", "Deleted the skill" in out, out)

        off = dict(cfg)
        off["allow_control"] = False
        out = tools.execute_tool("move_mouse", {"x": 500, "y": 500}, off, hooks)
        check("control tools respect the switch", "turned off" in out, out)
        off2 = dict(cfg)
        off2["allow_files"] = False
        out = tools.execute_tool("write_file", {"path": text_file, "content": "x"}, off2, hooks)
        check("file tools respect the switch", "turned off" in out, out)
        hooks2 = DummyHooks()
        hooks2.allow = False
        out = tools.execute_tool("run_command", {"command": "Write-Output no"}, dict(cfg), hooks2)
        check("command denied stays denied", "did not allow" in out, out)
    finally:
        server.shutdown()
        server.server_close()
        if old_mem is None:
            os.environ.pop("CLICKER_MEMORY", None)
        else:
            os.environ["CLICKER_MEMORY"] = old_mem
        memory.reset_store()
        try:
            for root_dir in (folder, store_dir):
                for root2, _dirs, files in os.walk(root_dir, topdown=False):
                    for name in files:
                        os.remove(os.path.join(root2, name))
                    for name in _dirs:
                        os.rmdir(os.path.join(root2, name))
                os.rmdir(root_dir)
        except OSError:
            pass


def test_bridge():
    from clicker import bridge as bridge_mod

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    class StubApp:
        def __init__(self):
            self.cfg = {"bridge_port": port}
            self.calls = []
            self.stopped = False

        def post(self, fn):
            self.calls.append(fn)

        def request_from_bridge(self, text):
            self.asked = text

        def cancel_running(self):
            self.stopped = True

        def open_panel(self):
            self.panel = True

    app = StubApp()
    local = bridge_mod.LocalBridge(app)
    local.start()
    try:
        if local.server is None:
            check("bridge started", False, "port busy")
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as resp:
            health = json.loads(resp.read().decode())
        check("bridge health", health.get("ok") is True and health.get("app") == "Clicker", str(health))
        req = urllib.request.Request(
            "http://127.0.0.1:%d/ask" % port,
            data=json.dumps({"text": "hello from a local tool"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            answer = json.loads(resp.read().decode())
        for fn in app.calls:
            fn()
        app.calls.clear()
        check("bridge ask works", answer.get("ok") is True and getattr(app, "asked", "") == "hello from a local tool", str(answer))
        with urllib.request.urlopen("http://127.0.0.1:%d/ask?q=from+url" % port, timeout=5) as resp:
            json.loads(resp.read().decode())
        for fn in app.calls:
            fn()
        app.calls.clear()
        check("bridge GET ask works", getattr(app, "asked", "") == "from url", getattr(app, "asked", ""))
        req = urllib.request.Request("http://127.0.0.1:%d/stop" % port, data=b"", method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            json.loads(resp.read().decode())
        for fn in app.calls:
            fn()
        check("bridge stop works", app.stopped is True)
        req = urllib.request.Request("http://127.0.0.1:%d/panel" % port, data=b"", method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            json.loads(resp.read().decode())
        for fn in app.calls:
            fn()
        check("bridge panel works", getattr(app, "panel", False) is True)
    finally:
        local.stop()

    from clicker import phone as phone_mod

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    pport = sock.getsockname()[1]
    sock.close()

    class PhoneStub:
        def __init__(self):
            self.cfg = {}
            self.busy = False
            self.stopped = False
            self.panel = False
            self.speaker = object()
            self.speaker_used = None

        def remote_ask(self, text, speaker=None):
            self.asked = text
            self.speaker_used = speaker
            return "Phone reply to: " + text

        def post(self, fn):
            fn()

        def cancel_running(self):
            self.stopped = True

        def open_panel(self):
            self.panel = True

    papp = PhoneStub()
    ph = phone_mod.PhoneServer(papp, port=pport, code="TEST1", bind="127.0.0.1", https_port=0)
    ph.start()
    try:
        base = "http://127.0.0.1:%d" % pport
        page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
        check("phone page served", "Clicker Remote" in page and "/api/ask" in page and "SpeechRecognition" in page, page[:60])
        status = json.loads(urllib.request.urlopen(base + "/api/status?code=TEST1", timeout=5).read().decode())
        check("phone status needs code", status.get("ok") is True)
        blocked = False
        try:
            urllib.request.urlopen(base + "/api/status?code=NOPE", timeout=5)
        except urllib.error.HTTPError as exc:
            blocked = exc.code == 403
        check("phone rejects bad code", blocked)
        req = urllib.request.Request(base + "/api/ask", data=json.dumps({"code": "TEST1", "text": "hello phone"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        ans = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        check("phone ask returns reply", ans.get("ok") is True and ans.get("reply") == "Phone reply to: hello phone" and papp.asked == "hello phone", str(ans))
        check("phone passes app speaker", papp.speaker_used is papp.speaker)
        req = urllib.request.Request(base + "/api/stop", data=json.dumps({"code": "TEST1"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).read()
        check("phone stop works", papp.stopped is True)
        req = urllib.request.Request(base + "/api/panel", data=json.dumps({"code": "TEST1"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).read()
        check("phone panel works", papp.panel is True)
        wake = json.loads(urllib.request.urlopen(base + "/api/wake?code=TEST1", timeout=5).read().decode())
        check("phone wake info", wake.get("ok") is True and len(wake.get("steps", [])) >= 3 and "mac" in wake, str(wake)[:120])
        check("phone url has code", "?code=TEST1" in ph.url and str(pport) in ph.url, ph.url)
        man = json.loads(urllib.request.urlopen(base + "/manifest.webmanifest", timeout=5).read().decode())
        check("phone manifest for Android install", man.get("display") == "standalone" and man.get("name") == "Clicker Remote" and len(man.get("icons", [])) >= 2, str(man)[:100])
        sw = urllib.request.urlopen(base + "/sw.js", timeout=5).read().decode()
        check("phone service worker", "addEventListener('fetch'" in sw and "/api/" in sw)
        icon = urllib.request.urlopen(base + "/icon-192.png", timeout=5).read()
        check("phone icon png", icon[:4] == b"\x89PNG" and len(icon) > 500, str(icon[:8]))
        check("phone page has no leftover placeholder", "__SECURE_URL__" not in page and 'const SECURE = "";' in page)
        check("phone page is Android ready", "manifest.webmanifest" in page and "enterkeyhint" in page and "touch-action:manipulation" in page and "isSecureContext" in page)
    finally:
        ph.stop()

    import ssl as _ssl
    if phone_mod.find_openssl():
        socks = []
        for _ in range(2):
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            socks.append((s, s.getsockname()[1]))
        for s, _p in socks:
            s.close()
        pp2, hport = socks[0][1], socks[1][1]
        import tempfile as _tempfile
        cert_dir = os.path.join(_tempfile.mkdtemp(prefix="clicker_certs_"), "certs")
        papp2 = PhoneStub()
        ph2 = phone_mod.PhoneServer(papp2, port=pp2, code="TEST2", bind="127.0.0.1", https_port=hport, cert_folder=cert_dir)
        ph2.start()
        try:
            if ph2.https_server is None:
                check("phone https link starts", False, "https server did not start")
            else:
                ctx = _ssl._create_unverified_context()
                hbase = ph2.secure_url.split("/?")[0]
                check("phone https url has code", ph2.secure_url.startswith("https://127.0.0.1:") and "code=TEST2" in ph2.secure_url and os.path.isfile(os.path.join(cert_dir, "cert.pem")), ph2.secure_url)
                hpage = urllib.request.urlopen(hbase + "/", timeout=10, context=ctx).read().decode("utf-8", "replace")
                check("phone https page", "Clicker Remote" in hpage and "__SECURE_URL__" not in hpage)
                hstatus = json.loads(urllib.request.urlopen(hbase + "/api/status?code=TEST2", timeout=10, context=ctx).read().decode())
                check("phone https status", hstatus.get("ok") is True, str(hstatus))
                req = urllib.request.Request(hbase + "/api/ask", data=json.dumps({"code": "TEST2", "text": "secure hi"}).encode(),
                                             headers={"Content-Type": "application/json"}, method="POST")
                hans = json.loads(urllib.request.urlopen(req, timeout=10, context=ctx).read().decode())
                check("phone https ask works", hans.get("reply") == "Phone reply to: secure hi", str(hans))
                http_page = urllib.request.urlopen("http://127.0.0.1:%d/" % pp2, timeout=8).read().decode("utf-8", "replace")
                check("phone http page shows secure banner", "Open secure link" in http_page and hbase in http_page)
        finally:
            ph2.stop()
    check("phone icon draws in 512", len(phone_mod.icon_png(512)) > 1000)
    try:
        import io as _icon_io
        from PIL import Image as _IconImage
        _ic = _IconImage.open(_icon_io.BytesIO(phone_mod.icon_png(256))).convert("RGBA")
        _ic_px = list(_ic.getdata())
        _has_white = any(p[0] > 235 and p[1] > 245 and p[2] > 245 and p[3] > 245 for p in _ic_px)
        _has_red = any(p[0] > 170 and p[1] < 150 and p[2] < 150 and p[3] > 180 for p in _ic_px)
        _has_blue = any(p[2] > 170 and p[0] < 170 and p[1] > 80 and p[3] > 180 for p in _ic_px)
        check("icon is a red and blue Jarvis reactor with cursor",
              _ic.size == (256, 256) and _has_white and _has_red and _has_blue
              and _ic.getpixel((0, 0))[3] == 0, "white=%s red=%s blue=%s" % (_has_white, _has_red, _has_blue))
    except Exception as exc:
        check("icon is a red and blue Jarvis reactor with cursor", False, repr(exc))

    from clicker.app import ClickerApp
    import threading as _threading
    sentinel = object()
    box = {"event": _threading.Event(), "text": None, "speaker": sentinel}
    fake_app = type("F", (), {})()
    fake_app._remote_waiter = box
    fake_app._reply_speaker = None
    ClickerApp._notify_remote(fake_app, "Remote hi")
    check("remote waiter notified", box["event"].is_set() and box["text"] == "Remote hi" and fake_app._remote_waiter is None)
    check("remote waiter keeps speaker", fake_app._reply_speaker is sentinel)

    class RecSpeaker:
        def __init__(self):
            self.calls = []

        def speak(self, text, rate=1.0, prefer=None, edge_voice=None):
            self.calls.append((text, rate, prefer, edge_voice))

    rec_spk = RecSpeaker()
    fake_app.cfg = {"speak": True, "speech_rate": 1.0, "persona": "jarvis"}
    fake_app.speaker = RecSpeaker()
    fake_app._speech_gen = 0
    ClickerApp.speak_text(fake_app, "Remote hello", with_pet=False, speaker=rec_spk)
    check("remote reply uses chosen speaker", len(rec_spk.calls) == 1 and rec_spk.calls[0][0] == "Remote hello"
          and rec_spk.calls[0][3] == "en-GB-RyanNeural" and fake_app.speaker.calls == [], str(rec_spk.calls))


def test_config_roundtrip():
    folder = tempfile.mkdtemp(prefix="clicker_cfg_")
    path = os.path.join(folder, "config.json")
    old = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_CONFIG"] = path
    try:
        cfg = config.load_config()
        check("default provider is free with no key", cfg["provider"] == "free" and cfg["model"]
              and not config.PROVIDERS["free"]["needs_key"] and "pollinations" in cfg["base_url"]
              and cfg["accent"] == "clicker" and cfg.get("custom_voices") == [], str(cfg))
        check("control switches default on", cfg["allow_control"] and cfg["allow_files"] and cfg["allow_commands"] and cfg["ask_commands"])
        check("pet on by default", cfg["show_pet"] is True)
        check("new defaults present", cfg["dictate_hotkey"] == "ctrl+alt+d" and cfg["bridge_port"] == 32123 and cfg["custom_instructions"] == "")
        cfg["api_key"] = "sk-saved"
        config.save_config(cfg)
        again = config.load_config()
        check("config saved and loaded", again["api_key"] == "sk-saved" and again["hotkey"] == "ctrl+alt+space" and again["voice_hotkey"] == "ctrl+alt+v")
        for provider in ("gemini", "openai", "custom", "unknown-old"):
            config.save_config({"provider": provider, "api_key": "", "base_url": "", "model": ""})
            fb = config.load_config()
            check("no key falls back to free for %s" % provider,
                  fb["provider"] == "free" and fb["api_key"] == ""
                  and "pollinations" in fb["base_url"] and fb["model"] == config.PROVIDERS["free"]["model"], str(fb))
        config.save_config({"provider": "gemini", "api_key": "k-test", "base_url": "", "model": ""})
        kept = config.load_config()
        check("provider with a key stays saved", kept["provider"] == "gemini" and kept["api_key"] == "k-test", str(kept))
    finally:
        if old is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old
        try:
            os.remove(path)
            os.rmdir(folder)
        except OSError:
            pass


def test_overlay_and_pet():
    from clicker.overlay import Overlay
    from clicker.pet import DesktopPet

    root = tk.Tk()
    root.withdraw()
    try:
        overlay = Overlay(root)
        overlay.show("Click Save to keep the file.", [{"x": 500.0, "y": 500.0, "label": "Save"}])
        root.update()
        items = overlay.canvas.find_all()
        check("overlay drew items", len(items) >= 6, len(items))
        overlay.hide()
        root.update()
        check("overlay hides", not overlay.visible)

        marks = [
            {"type": "circle", "x": 500, "y": 500, "label": "Here", "color": "green"},
            {"type": "box", "x1": 100, "y1": 100, "x2": 300, "y2": 200, "label": "Box"},
            {"type": "arrow", "x1": 200, "y1": 300, "x2": 500, "y2": 500},
            {"type": "line", "x1": 100, "y1": 600, "x2": 400, "y2": 600},
            {"type": "text", "x": 600, "y": 700, "text": "A note"},
        ]
        overlay.show_marks(marks)
        root.update()
        check("overlay marks drawn", overlay.visible and len(overlay.marks) == 5 and len(overlay.canvas.find_all()) >= 8, len(overlay.canvas.find_all()))
        overlay.clear_marks()
        root.update()
        check("overlay marks cleared", not overlay.visible and overlay.marks == [])

        from clicker.overlay import LiveBar
        livebar = LiveBar(root)
        livebar.show("Testing the bar")
        root.update()
        check("live bar shows", livebar.visible and len(livebar.canvas.find_all()) >= 3, len(livebar.canvas.find_all()))
        livebar.hide()
        check("live bar hides", not livebar.visible)

        pet = DesktopPet(root, enabled=True)
        pet.set_state("working")
        pet.update_position()
        pet.draw()
        root.update()
        pet_items = pet.canvas.find_all()
        check("pet drew itself", len(pet_items) >= 5 and pet.visible, len(pet_items))
        from clicker import theme
        theme.set_accent("purple")
        pet.set_state("idle")
        pet.draw()
        check("pet follows theme color", len(pet.canvas.find_all()) >= 10)
        theme.set_accent("cyan")
        pet.set_enabled(False)
        pet.hide()
        check("pet can hide", not pet.visible)
        pet.alive = False
    finally:
        root.destroy()


@contextmanager
def hidden_tk_windows():
    """Keep every test window hidden so self-check never flashes on the user's screen."""
    orig_init = tk.Toplevel.__init__
    orig_deiconify = tk.Toplevel.deiconify
    orig_wm_deiconify = tk.Toplevel.wm_deiconify
    orig_lift = tk.Toplevel.lift

    def hidden_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        try:
            self.withdraw()
        except Exception:
            pass

    def hidden_deiconify(self):
        try:
            self.withdraw()
        except Exception:
            pass

    tk.Toplevel.__init__ = hidden_init
    tk.Toplevel.deiconify = hidden_deiconify
    tk.Toplevel.wm_deiconify = hidden_deiconify
    tk.Toplevel.lift = lambda self: None
    try:
        yield
    finally:
        tk.Toplevel.__init__ = orig_init
        tk.Toplevel.deiconify = orig_deiconify
        tk.Toplevel.wm_deiconify = orig_wm_deiconify
        tk.Toplevel.lift = orig_lift


def main():
    with hidden_tk_windows():
        _run_checks()


def _run_checks():
    probe_root = tk.Tk()
    probe_root.withdraw()
    try:
        probe = tk.Toplevel(probe_root)
        probe.deiconify()
        probe_root.update()
        check("self-check test windows stay hidden", not probe.winfo_ismapped())
        probe.destroy()
    finally:
        probe_root.destroy()
    test_parsing()
    test_screen()
    test_memory_store()
    test_ai_mock()
    test_agent_loop()
    test_tools()
    test_bridge()
    test_config_roundtrip()
    test_overlay_and_pet()
    test_accounts()
    test_phone_link()
    test_tasks()
    test_settings_voice()
    test_hands_free()
    test_wake_word()
    test_creative_extras()
    test_more_voices()
    test_phone_games()
    test_android_wrapper()
    test_tutorial_profile()
    test_uncensored_mode()
    test_github_repo()
    test_self_running_missions()
    test_daily_schedule()
    test_stability_fixes()
    test_bluetooth_audio()
    test_bluetooth_repair()
    test_game_remake()
    test_projects_and_more()
    test_free_colors_voices()
    test_anywhere_and_projects()
    test_phone_assistant_and_organizer()
    test_assistant_voices()
    test_multiple_workflows()
    test_jarvis_home_and_briefing()
    test_personal_assistant_features()
    test_jarvis_core()
    test_skydive_heyclicky_freefall()
    test_jarvis_screen_and_controls()
    test_realtime_voice_mode()
    test_jarvis_pc_mini_and_speed()
    test_chrome_extension()
    test_downloads_and_mac()
    test_ai_accounts()
    print("\nAll %d checks passed." % len(PASSED))


def test_accounts():
    from clicker import accounts as accounts_mod
    from clicker import tools as tools_mod

    folder = tempfile.mkdtemp(prefix="clicker_accounts_")
    old_env = os.environ.get("CLICKER_ACCOUNTS")
    os.environ["CLICKER_ACCOUNTS"] = os.path.join(folder, "accounts.json")
    cfg = {"allow_files": True, "allow_control": True, "allow_commands": True, "search_endpoint": "http://127.0.0.1:1/",
           "accent": "cyan", "persona": "jarvis"}
    old_imap = accounts_mod.imaplib.IMAP4_SSL
    old_smtp = accounts_mod.smtplib.SMTP_SSL
    try:
        out = tools_mod.execute_tool("accounts", {"action": "help"}, cfg, None)
        check("accounts help explains Gmail app password", "apppasswords" in out and "2-Step Verification" in out and "no limit" in out, out[:120])
        out = tools_mod.execute_tool("accounts", {"action": "add", "service": "gmail", "email": "ada@example.com",
                                                    "label": "Ada Mail", "password": "abcd efgh ijkl mnop", "notes": "main mail"}, cfg, None)
        check("accounts add gmail", "Connected gmail account" in out and "Total accounts: 1" in out and "Gmail is ready" in out, out)
        services = ["twitch", "youtube", "tiktok", "instagram", "x", "discord", "github", "outlook", "facebook", "reddit",
                    "spotify", "google", "twitch", "youtube", "tiktok", "instagram", "x", "discord", "github", "outlook",
                    "facebook", "reddit", "spotify", "google", "twitch", "youtube", "tiktok", "google", "gmail"]
        for i, service in enumerate(services):
            out = tools_mod.execute_tool("accounts", {"action": "add", "service": service, "email": "user%d@example.com" % i,
                                                        "label": "%s %d" % (service, i), "notes": "work"}, cfg, None)
        check("accounts unlimited", "Total accounts: 30" in out, out)
        out = tools_mod.execute_tool("accounts", {"action": "list"}, cfg, None)
        check("accounts list hides passwords", "Connected accounts (30, no limit)" in out and "Ada Mail" in out
              and "abcd efgh" not in out and "[Gmail ready]" in out and "user0@example.com" in out, out[:200])
        raw_file = open(os.environ["CLICKER_ACCOUNTS"], "r", encoding="utf-8").read()
        check("account password not stored in plain text", "abcd efgh" not in raw_file and "secret" in raw_file)
        check("account password decrypts", accounts_mod.load_accounts()[0]["password"] == "abcd efgh ijkl mnop")
        out = tools_mod.execute_tool("accounts", {"action": "update", "query": "Ada Mail", "notes": "bills and work"}, cfg, None)
        out2 = tools_mod.execute_tool("accounts", {"action": "list"}, cfg, None)
        check("accounts update notes", "Updated account Ada Mail" in out and "bills and work" in out2, out2[:200])
        check("account open finds service url", accounts_mod.SERVICE_URLS["twitch"].startswith("https://dashboard.twitch.tv"))
        out = tools_mod.execute_tool("accounts", {"action": "remove", "query": "gmail 28"}, cfg, None)
        check("accounts remove", "Removed account gmail 28" in out and "Total accounts: 29" in out, out)

        class FakeIMAP:
            def __init__(self, host, port=993, ssl_context=None):
                self.host = host
                self.login_args = None
                self.logged_out = False

            def login(self, user, pwd):
                self.login_args = (user, pwd)
                return ("OK", [b"ok"])

            def select(self, mailbox="INBOX"):
                self.mailbox = mailbox
                return ("OK", [b"1"])

            def uid(self, cmd, *args):
                cmd = cmd.lower()
                if cmd == "search":
                    return ("OK", [b"101 102"])
                if cmd == "fetch":
                    uid = int(args[0])
                    if "HEADER" in str(args[1]):
                        headers = (b"From: Ada <ada@example.com>\r\nSubject: Hello Clicker\r\n"
                                   b"Date: Fri, 18 Dec 2026 10:00:00 +0000\r\n\r\n")
                        meta = ("1 (UID %d FLAGS (%s) BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {%d}" % (
                            uid, "\\Seen" if uid == 101 else "", len(headers))).encode()
                        return ("OK", [(meta, headers), b")"])
                    full = (b"From: Ada <ada@example.com>\r\nTo: ada@example.com\r\nSubject: Hello Clicker\r\n"
                            b"Date: Fri, 18 Dec 2026 10:00:00 +0000\r\n\r\nPlease send the report.\r\n")
                    meta = ("1 (UID %d RFC822 {%d}" % (uid, len(full))).encode()
                    return ("OK", [(meta, full), b")"])
                return ("OK", [b""])

            def logout(self):
                self.logged_out = True

        class FakeSMTP:
            sent = []

            def __init__(self, host, port=465, context=None):
                self.host = host
                self.logged_in = None
                self.quit_called = False

            def login(self, user, pwd):
                self.logged_in = (user, pwd)

            def send_message(self, msg, from_addr=None, to_addrs=None):
                FakeSMTP.sent.append((from_addr, list(to_addrs or []), msg["Subject"], msg.get_content().strip()))

            def quit(self):
                self.quit_called = True

        accounts_mod.imaplib.IMAP4_SSL = lambda host, port=993, ssl_context=None: FakeIMAP(host, port, ssl_context)
        accounts_mod.smtplib.SMTP_SSL = lambda host, port=465, context=None: FakeSMTP(host, port, context)
        out = tools_mod.execute_tool("gmail", {"action": "inbox", "account": "Ada Mail"}, cfg, None)
        check("gmail inbox lists mail and unread", "Hello Clicker" in out and "[UNREAD]" in out and "ada@example.com" in out
              and "uid 101" in out and "uid 102" in out, out)
        out = tools_mod.execute_tool("gmail", {"action": "read", "account": "ada@example.com", "uid": "102"}, cfg, None)
        check("gmail read gets body", "Please send the report." in out and "Subject: Hello Clicker" in out, out)
        out = tools_mod.execute_tool("gmail", {"action": "send", "account": "Ada Mail", "to": "bob@example.com",
                                                "subject": "Report", "body": "Here is the report."}, cfg, None)
        check("gmail send uses account", "Sent email from ada@example.com" in out and len(FakeSMTP.sent) == 1
              and FakeSMTP.sent[0][0] == "ada@example.com" and FakeSMTP.sent[0][1] == ["bob@example.com"]
              and FakeSMTP.sent[0][2] == "Report" and "Here is the report." in FakeSMTP.sent[0][3], str(FakeSMTP.sent))
        out = tools_mod.execute_tool("gmail", {"action": "inbox", "account": "no such account"}, cfg, None)
        check("gmail reports unknown account", "No connected Gmail account matches" in out, out)
        check("accounts prompt rule", "Accounts with no limit" in prompt.SYSTEM_PROMPT and "gmail tool" in prompt.SYSTEM_PROMPT)
    except Exception as exc:
        check("accounts test block ran", False, repr(exc))
    finally:
        accounts_mod.imaplib.IMAP4_SSL = old_imap
        accounts_mod.smtplib.SMTP_SSL = old_smtp
        if old_env is None:
            os.environ.pop("CLICKER_ACCOUNTS", None)
        else:
            os.environ["CLICKER_ACCOUNTS"] = old_env


def test_phone_link():
    from types import SimpleNamespace
    from clicker import app as app_mod

    root = tk.Tk()
    root.withdraw()
    try:
        phone = SimpleNamespace(url="http://10.0.0.5:8765/?code=ZX9",
                                secure_url="https://10.0.0.5:8766/?code=ZX9", code="ZX9")
        shown = []
        livebar = SimpleNamespace(show=lambda text: shown.append(text), hide=lambda: None)
        bar = SimpleNamespace(hide=lambda: None)
        fake = SimpleNamespace(root=root, phone=phone, cfg={}, busy=False, livebar=livebar, bar=bar,
                               phone_win=None, settings_win=None, last_phone_clipboard=None)
        info = app_mod.phone_link_info(fake)
        check("phone link info picks secure link", info["on"] and info["link"].startswith("https://")
              and info["code"] == "ZX9" and "Code: ZX9" in info["both"] and info["link"] in info["both"], str(info))
        info2 = app_mod.phone_link_info(SimpleNamespace(phone=SimpleNamespace(
            url="http://1.2.3.4:8765/?code=ab12", secure_url="", code="")))
        check("phone link info falls back to http link", info2["on"] and info2["link"].startswith("http://")
              and info2["code"] == "ab12", str(info2))
        app_mod.ClickerApp.show_phone_link(fake, copy=True)
        root.update()
        clip = root.clipboard_get()
        check("phone window shows link and code", fake.phone_win is not None
              and shown and "Phone link and code copied" in shown[-1]
              and "https://10.0.0.5:8766/?code=ZX9" in clip and "Code: ZX9" in clip
              and "copied" in fake.phone_win.status_var.get().lower(), clip)
        first_win = fake.phone_win
        app_mod.ClickerApp.show_phone_link(fake, copy=True)
        check("phone window reuses open window", fake.phone_win is first_win)
        fake.phone_win.copy_code()
        root.update()
        check("phone window copies code", root.clipboard_get() == "ZX9"
              and "Code copied" in fake.phone_win.status_var.get(), root.clipboard_get())
        fake.phone_win.close()
        check("phone window closes", fake.phone_win is None)

        old_cfg_env = os.environ.get("CLICKER_CONFIG")
        os.environ["CLICKER_CONFIG"] = os.path.join(tempfile.mkdtemp(prefix="clicker_intro_"), "config.json")
        try:
            calls = []
            intro = SimpleNamespace(_phone_intro_pending=True, cfg={"phone_link_shown": False}, phone=phone,
                                    show_phone_link=lambda copy=True: calls.append(copy))
            app_mod.ClickerApp._maybe_show_first_phone_link(intro)
            app_mod.ClickerApp._maybe_show_first_phone_link(intro)
            with open(os.environ["CLICKER_CONFIG"], "r", encoding="utf-8") as f:
                saved = json.load(f)
            check("first run shows phone link once", calls == [True] and intro.cfg["phone_link_shown"] is True
                  and saved.get("phone_link_shown") is True, str(calls))
            check("default config tracks phone intro", config.default_config().get("phone_link_shown") is False)
            tray_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clicker", "tray.py"), encoding="utf-8").read()
            check("tray has show phone link action", "Show phone link and code" in tray_src and "show_phone_link" in tray_src)
        finally:
            if old_cfg_env is None:
                os.environ.pop("CLICKER_CONFIG", None)
            else:
                os.environ["CLICKER_CONFIG"] = old_cfg_env
    except Exception as exc:
        check("phone link test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_tasks():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import tools as tools_mod

    old_env = os.environ.get("CLICKER_MEMORY")
    os.environ["CLICKER_MEMORY"] = os.path.join(tempfile.mkdtemp(prefix="clicker_tasks_"), "memory.json")
    memory.reset_store()
    cfg = {"allow_files": True, "allow_control": True, "allow_commands": True, "accent": "cyan", "persona": "jarvis"}
    try:
        store = memory.get_store()
        due = (datetime.now() - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        out = tools_mod.execute_tool("add_routine", {"prompt": "Read my unread Gmail for ada@example.com and summarize what needs a reply.",
                                                    "due": due, "repeat": "daily", "text": "Morning mail brief"}, cfg, None)
        check("task can be scheduled", "Added scheduled task id=" in out and "Morning mail brief" in out, out)
        rid = out.split("id=")[1].split(" ")[0]
        fired = store.due_reminders()
        check("due task fires with full prompt", len(fired) == 1 and fired[0]["kind"] == "routine"
              and fired[0]["prompt"].startswith("Read my unread Gmail"), str(fired))
        rolled = store.get_reminder(rid)
        check("repeating task rolls to next day", rolled and rolled["due"] > fired[0]["due"] and rolled["repeat"] == "daily", str(rolled))

        started = []
        fake = SimpleNamespace(busy=True, _routine_queue=[], start_task=lambda *a, **k: started.append((a, k)))
        fake.start_routine = lambda entry: app_mod.ClickerApp.start_routine(fake, entry)
        fake._next_routine = lambda: app_mod.ClickerApp._next_routine(fake)
        app_mod.ClickerApp.start_routine(fake, fired[0])
        check("busy task waits in queue", len(fake._routine_queue) == 1 and started == [])
        fake.busy = False
        app_mod.ClickerApp._next_routine(fake)
        check("queued task starts after", len(started) == 1 and started[0][0][0].startswith("Read my unread Gmail")
              and started[0][1]["kind"] == "routine" and started[0][1]["routine_id"] == rid
              and started[0][1]["prompt_bar"] is False and fake._routine_queue == [], str(started))

        class _Bar:
            visible = False

            def set_busy(self, busy):
                pass

            def clear_text(self):
                pass

            def set_status(self, text):
                pass

            def show(self):
                pass

            def focus_entry(self):
                pass

        app_stub = SimpleNamespace(
            busy=True, cancel_event=threading.Event(), pause_event=threading.Event(),
            livebar=SimpleNamespace(hide=lambda: None), set_pet=lambda state: None,
            speaker=SimpleNamespace(stop=lambda: None), _notify_remote=lambda text: None,
            closed_by_user=False, restore_bar=False, history=[], bar=_Bar(),
            overlay=SimpleNamespace(show=lambda text, points: None), speak_text=lambda *a, **k: None,
            stream_text=lambda text: None, _reset_speech_queue=lambda: None,
            _speak_after_early=lambda *a, **k: None, _early_spoken="",
            _reply_speaker=None, panel_win=None, store=store, last_answer="", _routine_queue=[],
            _next_routine=lambda: None)
        app_mod.ClickerApp.finish_task(app_stub, "Read my unread Gmail for ada@example.com",
                                        ("ok", "You have 3 bills to pay."), "routine", rid)
        saved = store.get_reminder(rid)
        check("task result saved", saved and saved["last_result"] == "You have 3 bills to pay."
              and saved["runs"] == 1 and saved["last_run"], str(saved))
        check("task run saved to history", any(h.get("kind") == "routine" and "3 bills" in h.get("answer", "")
                                               for h in store.snapshot().get("history", [])),
              str(store.snapshot().get("history", [])[-2:]))
        out = tools_mod.execute_tool("list_reminders", {}, cfg, None)
        check("list shows task last result", ("id=%s" % rid) in out and "runs=1" in out and "3 bills" in out, out)
        out = tools_mod.execute_tool("get_task_result", {"id": rid}, cfg, None)
        check("task result tool reads full result", "You have 3 bills to pay." in out and "Morning mail brief" in out, out)
        called = []
        hooks = SimpleNamespace(app=SimpleNamespace(post=lambda fn: fn(), start_routine=lambda entry: called.append(entry)))
        out = tools_mod.execute_tool("run_task", {"id": rid}, cfg, hooks)
        check("run_task starts task now", "will run now" in out and len(called) == 1 and called[0]["id"] == rid, out)
        out = tools_mod.execute_tool("run_task", {"id": "missing"}, cfg, hooks)
        check("run_task rejects bad id", "No reminder or task" in out, out)
        check("task prompt rule present", "Google Gemini Tasks" in prompt.SYSTEM_PROMPT
              and "get_task_result" in prompt.SYSTEM_PROMPT and "run_task" in prompt.SYSTEM_PROMPT)
        panel_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clicker", "panel.py"), encoding="utf-8").read()
        check("panel has task result button", "show_reminder_result" in panel_src and 'self._btn(row, "Result"' in panel_src)
    except Exception as exc:
        check("task test block ran", False, repr(exc))
    finally:
        if old_env is None:
            os.environ.pop("CLICKER_MEMORY", None)
        else:
            os.environ["CLICKER_MEMORY"] = old_env
        memory.reset_store()


def test_settings_voice():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import personas

    root = tk.Tk()
    root.withdraw()
    try:
        captured = {}
        base_cfg = {
            "provider": "gemini", "api_key": "test-key", "base_url": "https://example.invalid/v1",
            "model": "gemini-3.8-flash", "hotkey": "ctrl+alt+space", "voice_hotkey": "ctrl+alt+v",
            "dictate_hotkey": "ctrl+alt+d", "pause_hotkey": "ctrl+alt+p", "persona": "friday",
            "voice": "auto", "accent": "cyan", "custom_instructions": "", "speak": True,
            "allow_control": True, "allow_files": True, "allow_commands": True, "ask_commands": True, "show_pet": True,
        }

        def apply_config(cfg):
            captured["cfg"] = cfg
            return None

        stub = SimpleNamespace(root=root, settings_win=None, cfg=dict(base_cfg), apply_config=apply_config,
                               after_settings_saved=lambda first: captured.setdefault("after", first))
        win = app_mod.SettingsWindow(stub, first_run=False)
        stub.settings_win = win
        from clicker import config as config_mod
        fb_label = config_mod.PROVIDERS["freebuff"]["label"]
        win.provider_var.set(fb_label)
        win.provider_changed()
        check("settings fills Freebuff provider", win.url_var.get() == "https://api.freebuff.page/v1"
              and win.model_var.get() == "deepseek/deepseek-v4-flash-fast"
              and "freebuff.com/account/api" in win.hint.cget("text")
              and "Freebuff AI" in win.hint.cget("text"), win.hint.cget("text"))
        oa_label = config_mod.PROVIDERS["openai"]["label"]
        win.provider_var.set(oa_label)
        win.provider_changed()
        check("settings fills ChatGPT provider", win.url_var.get() == "https://api.openai.com/v1"
              and win.model_var.get() == "gpt-4.1-mini"
              and "paid" in win.hint.cget("text").lower(), win.hint.cget("text"))
        cl_label = config_mod.PROVIDERS["anthropic"]["label"]
        win.provider_var.set(cl_label)
        win.provider_changed()
        claude_ok = (win.url_var.get() == "https://api.anthropic.com/v1/"
                     and win.model_var.get() == "claude-sonnet-5-5"
                     and "paid" in win.hint.cget("text").lower()
                     and "platform.claude.com/settings/keys" in win.hint.cget("text"))
        ds_label = config_mod.PROVIDERS["deepseek"]["label"]
        win.provider_var.set(ds_label)
        win.provider_changed()
        deepseek_ok = (win.url_var.get() == "https://api.deepseek.com/v1"
                       and win.model_var.get() == "deepseek-flash"
                       and "platform.deepseek.com/api_keys" in win.hint.cget("text"))
        check("settings fills Claude and DeepSeek providers", claude_ok and deepseek_ok,
              str((claude_ok, deepseek_ok, win.hint.cget("text"))))
        any_label = config_mod.PROVIDERS["custom"]["label"]
        win.provider_var.set(any_label)
        win.provider_changed()
        check("settings explains Any AI provider", "OpenAI-compatible" in win.hint.cget("text")
              and "Ollama" not in win.hint.cget("text"), win.hint.cget("text"))
        win.provider_var.set(config_mod.PROVIDERS["gemini"]["label"])
        win.provider_changed()
        check("settings voice dropdown is not the hotkey", win.voice_var.get() == personas.EDGE_VOICE_CHOICES["auto"]
              and win.voice_hotkey_var.get() == "ctrl+alt+v", win.voice_var.get())
        win.persona_var.set(personas.PERSONAS["sakura"]["label"])
        win.voice_var.set(personas.EDGE_VOICE_CHOICES["maisie"])
        win.accent_var.set("Purple")
        win.save()
        saved = captured.get("cfg", {})
        check("settings saves Sakura voice and purple", saved.get("persona") == "sakura" and saved.get("voice") == "maisie"
              and saved.get("accent") == "purple" and saved.get("voice_hotkey") == "ctrl+alt+v", str(saved)[:220])
        check("Sakura British voice resolves", personas.edge_voice(saved) == "en-GB-MaisieNeural"
              and personas.voice_prefer(saved) == personas.PERSONAS["sakura"]["voice_prefer"])
        check("Sakura anime voice choice resolves", personas.EDGE_VOICE_CHOICES["nanami"] == "Anime girl - Nanami (Japanese accent)"
              and personas.EDGE_FOR_KEY["nanami"] == "ja-JP-NanamiNeural")
    except Exception as exc:
        check("settings voice test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_hands_free():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import voice as voice_mod

    root = tk.Tk()
    root.withdraw()
    try:
        cfg = {
            "provider": "gemini", "api_key": "test-key", "base_url": "https://example.invalid/v1",
            "model": "gemini-3.8-flash", "hotkey": "ctrl+alt+space", "voice_hotkey": "ctrl+alt+v",
            "dictate_hotkey": "ctrl+alt+d", "pause_hotkey": "ctrl+alt+p", "persona": "sakura",
            "voice": "maisie", "accent": "purple", "custom_instructions": "", "speak": True,
            "speech_rate": 1.0, "allow_control": True, "allow_files": True, "allow_commands": True,
            "ask_commands": True, "show_pet": True,
        }

        class FakeRecorder:
            def __init__(self):
                self.started = False
                self.stopped = 0
                self.cancelled = 0
                self.recording = False
                self.started_at = 0.0
                self.last_loud_at = 0.0
                self.loud_seconds = 0.0

            def start(self):
                self.started = True
                self.recording = True
                self.started_at = time.time()
                self.last_loud_at = 0.0
                self.loud_seconds = 0.0

            def stop(self):
                self.stopped += 1
                self.recording = False
                return b"0" * 16000

            def cancel(self):
                self.cancelled += 1
                self.recording = False

        rec = FakeRecorder()
        tasks = []
        pets = []

        def run_bg(work, on_ok, on_err=None):
            tasks.append((work, on_ok, on_err))

        stub = SimpleNamespace(
            root=root, cfg=dict(cfg), busy=False, recorder=rec, run_bg=run_bg,
            set_pet=lambda state: pets.append(state), submit=lambda *a, **k: None,
            copy_answer=lambda: None, open_settings=lambda: None, close_all=lambda: None,
            finish_dictation=lambda *a, **k: None,
        )
        bar = app_mod.InputBar(stub)
        stub.bar = bar
        bar.visible = True

        bar.toggle_hands_free()
        check("hands-free turns on and starts listening", bar.hands_free and rec.started and bar.recording
              and bar.hands_free_btn.cget("text") == "Hands-free: ON" and "speak now" in bar.status.cget("text"),
              bar.status.cget("text"))

        rec.started_at = time.time() - 3.0
        rec.last_loud_at = time.time() - 2.0
        rec.loud_seconds = 0.6
        bar._hands_free_tick()
        check("hands-free sends the turn after a pause",
              (not bar.recording) and rec.stopped == 1 and len(tasks) == 1,
              "recording=%s stopped=%s tasks=%s" % (bar.recording, rec.stopped, len(tasks)))

        bar.recording = False
        bar.start_talk()
        rec.started_at = time.time() - 0.5
        rec.last_loud_at = time.time() - 0.2
        rec.loud_seconds = 0.6
        bar._hands_free_tick()
        check("hands-free keeps listening while the user speaks", bar.recording and rec.stopped == 1,
              "recording=%s stopped=%s" % (bar.recording, rec.stopped))

        bar.toggle_hands_free()
        check("hands-free turns off and drops the open recording", (not bar.hands_free) and (not bar.recording)
              and rec.cancelled == 1 and bar.hands_free_btn.cget("text") == "Hands-free"
              and "Hands-free is off" in bar.status.cget("text"), bar.status.cget("text"))

        bar.toggle_hands_free()
        rec.started_at = time.time() - 20.0
        rec.last_loud_at = 0.0
        rec.loud_seconds = 0.0
        bar._hands_free_tick()
        check("hands-free listens again when it hears nothing", (not bar.recording) and rec.cancelled == 2
              and "did not hear you" in bar.status.cget("text")
              and bar._loop_job is not None, bar.status.cget("text"))
        bar.hide()
        check("hiding the bar turns hands-free off", (not bar.hands_free) and (not bar.visible)
              and bar._loop_job is None, str(bar._loop_job))

        restarted = []
        fake_app = SimpleNamespace(
            bar=SimpleNamespace(hands_free=True, visible=True, recording=False,
                                start_talk=lambda: restarted.append("talk")),
            busy=False, closed_by_user=False,
        )
        app_mod.ClickerApp._hands_free_after_answer(fake_app)
        check("hands-free listens again after an answer", restarted == ["talk"], str(restarted))
        for hands_free, visible, recording, busy, closed in ((False, True, False, False, False),
                                                             (True, False, False, False, False),
                                                             (True, True, True, False, False),
                                                             (True, True, False, True, False),
                                                             (True, True, False, False, True)):
            fake_app.bar.hands_free = hands_free
            fake_app.bar.visible = visible
            fake_app.bar.recording = recording
            fake_app.busy = busy
            fake_app.closed_by_user = closed
            app_mod.ClickerApp._hands_free_after_answer(fake_app)
        check("hands-free stays quiet when it should not listen", restarted == ["talk"], str(restarted))

        class FakeSpeaker:
            def __init__(self):
                self.calls = []

            def speak(self, text, rate=1.0, prefer=None, edge_voice=None, on_done=None):
                self.calls.append((text, rate, prefer, edge_voice, on_done))
                if on_done:
                    on_done()

        spk = FakeSpeaker()
        done = []
        fake_app2 = SimpleNamespace(
            cfg=dict(cfg), root=SimpleNamespace(after=lambda ms, fn: fn()), speaker=spk,
            post=lambda fn: fn(), _speech_gen=0, set_pet=lambda state: None,
        )
        app_mod.ClickerApp.speak_text(fake_app2, "Hello there.", with_pet=False, on_done=lambda: done.append(1))
        check("spoken answer tells hands-free when the voice ends", len(done) == 1 and len(spk.calls) == 1
              and spk.calls[0][3] == "en-GB-MaisieNeural" and callable(spk.calls[0][4]), str(spk.calls))

        spk2 = voice_mod.Speaker()
        marks = []
        spk2._gen = 7
        spk2._call_done(7, lambda: marks.append("yes"))
        spk2._call_done(8, lambda: marks.append("stale"))
        seen = {}

        def fake_edge(gen, text, rate, edge_voice, on_done=None):
            seen["on_done"] = on_done
            return True

        spk2._speak_edge = fake_edge
        spk2._run(7, "hi", 1.0, None, "en-GB-MaisieNeural", lambda: marks.append("run"))
        check("speaker runs done callback only for the current voice", marks == ["yes"] and callable(seen.get("on_done")),
              str(marks))
    except Exception as exc:
        check("hands-free test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_wake_word():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import wake as wake_mod

    hit, rest = wake_mod.match_wake("Hey Clicker")
    check("wake phrase matches alone", hit and rest == "", repr((hit, rest)))
    hit, rest = wake_mod.match_wake("hey, clicker! what time is it?")
    check("wake phrase keeps the command after it", hit and rest == "what time is it?", repr((hit, rest)))
    hit, rest = wake_mod.match_wake("Hey Clicker, open Notepad")
    check("wake phrase strips the comma", hit and rest == "open Notepad", repr((hit, rest)))
    check("wake phrase ignores other speech", not wake_mod.match_wake("Clicker is a nice app")[0]
          and not wake_mod.match_wake("Hello, how are you?")[0])

    import io
    import wave
    import numpy as np
    wav = wake_mod._wav_bytes([np.zeros((160, 1), dtype=np.int16)])
    with wave.open(io.BytesIO(wav), "rb") as reader:
        check("wake audio is 16 kHz mono WAV", reader.getframerate() == 16000 and reader.getnchannels() == 1
              and reader.getnframes() == 160, str(reader.getparams()))
    check("wake word is off by default", config.default_config().get("wake_word") is False)

    class FakeWake:
        instances = []

        def __init__(self, transcribe, should_pause, on_wake):
            self.started = False
            self.stopped = False
            FakeWake.instances.append(self)

        def start(self):
            self.started = True

        def stop(self):
            self.stopped = True

    orig = app_mod.WakeListener
    app_mod.WakeListener = FakeWake
    try:
        holder = SimpleNamespace(cfg={"wake_word": False}, wake_listener=None,
                                 _wake_transcribe=lambda wav: "", _wake_paused=lambda: False,
                                 _wake_heard=lambda rest: None)
        app_mod.ClickerApp.restart_wake_listener(holder)
        check("wake listener stays off when setting is off", holder.wake_listener is None and not FakeWake.instances)
        holder.cfg["wake_word"] = True
        app_mod.ClickerApp.restart_wake_listener(holder)
        first = holder.wake_listener
        check("wake listener starts when setting is on", isinstance(first, FakeWake) and first.started
              and len(FakeWake.instances) == 1)
        app_mod.ClickerApp.restart_wake_listener(holder)
        second = holder.wake_listener
        check("wake listener restarts on setting change", first.stopped and second is not first and second.started
              and len(FakeWake.instances) == 2)
        holder.cfg["wake_word"] = False
        app_mod.ClickerApp.restart_wake_listener(holder)
        check("wake listener stops when setting turns off", second.stopped and holder.wake_listener is None)
    finally:
        app_mod.WakeListener = orig

    calls = {"submit": [], "start": [], "show": 0}
    bar = SimpleNamespace(visible=False, recording=False,
                          show=lambda: calls.__setitem__("show", calls["show"] + 1),
                          set_status=lambda text: None,
                          start_talk=lambda wake=False: calls["start"].append(wake))
    holder = SimpleNamespace(cfg={"wake_word": True}, busy=False, bar=bar, settings_win=None,
                             closed_by_user=True, submit=lambda text: calls["submit"].append(text))
    app_mod.ClickerApp._on_wake(holder, "what time is it")
    check("wake word with a command asks it", calls["submit"] == ["what time is it"] and calls["show"] == 1
          and calls["start"] == [], str(calls))
    calls["submit"].clear(); calls["start"].clear(); calls["show"] = 0
    bar.visible = True
    app_mod.ClickerApp._on_wake(holder, "")
    check("wake word alone starts listening for a question", calls["start"] == [True] and calls["show"] == 0
          and calls["submit"] == [], str(calls))
    calls["start"].clear(); calls["submit"].clear(); calls["show"] = 0
    holder.busy = True
    app_mod.ClickerApp._on_wake(holder, "open Notepad")
    holder.busy = False
    bar.recording = True
    app_mod.ClickerApp._on_wake(holder, "open Notepad")
    bar.recording = False
    holder.cfg["wake_word"] = False
    app_mod.ClickerApp._on_wake(holder, "open Notepad")
    check("wake word waits while busy and respects the setting", calls["start"] == [] and calls["submit"] == []
          and calls["show"] == 0, str(calls))

    spk = SimpleNamespace(is_active=lambda: False)
    paused_app = SimpleNamespace(busy=False, bar=SimpleNamespace(recording=False), settings_win=None, speaker=spk)
    check("wake listener listens while Clicker is idle", app_mod.ClickerApp._wake_paused(paused_app) is False)
    paused_app.busy = True
    c1 = app_mod.ClickerApp._wake_paused(paused_app)
    paused_app.busy = False
    paused_app.bar.recording = True
    c2 = app_mod.ClickerApp._wake_paused(paused_app)
    paused_app.bar.recording = False
    paused_app.settings_win = object()
    c3 = app_mod.ClickerApp._wake_paused(paused_app)
    paused_app.settings_win = None
    spk.is_active = lambda: True
    c4 = app_mod.ClickerApp._wake_paused(paused_app)
    check("wake listener pauses while busy, recording, in Settings or speaking", c1 and c2 and c3 and c4,
          str((c1, c2, c3, c4)))

    root = tk.Tk()
    root.withdraw()
    try:
        base_cfg = {
            "provider": "gemini", "api_key": "test-key", "base_url": "https://example.invalid/v1",
            "model": "gemini-3.8-flash", "hotkey": "ctrl+alt+space", "voice_hotkey": "ctrl+alt+v",
            "dictate_hotkey": "ctrl+alt+d", "pause_hotkey": "ctrl+alt+p", "persona": "sakura",
            "voice": "maisie", "accent": "purple", "custom_instructions": "", "speak": True,
            "allow_control": True, "allow_files": True, "allow_commands": True, "ask_commands": True, "show_pet": True,
        }
        captured = {}

        def apply_config(cfg):
            captured["cfg"] = cfg
            return None

        stub = SimpleNamespace(root=root, settings_win=None, cfg=dict(base_cfg), apply_config=apply_config,
                               after_settings_saved=lambda first: None)
        win = app_mod.SettingsWindow(stub, first_run=False)
        stub.settings_win = win
        check("settings shows wake word switch off by default", win.wake_var.get() is False)
        win.wake_var.set(True)
        win.save()
        check("settings saves wake word on", captured.get("cfg", {}).get("wake_word") is True,
              str(captured.get("cfg", {}).get("wake_word")))
        on_cfg = dict(base_cfg, wake_word=True)
        stub.cfg = on_cfg
        win2 = app_mod.SettingsWindow(stub, first_run=False)
        check("settings shows wake word switch on when saved", win2.wake_var.get() is True)
        win2.wake_var.set(False)
        win2.save()
        check("settings turns wake word off", captured.get("cfg", {}).get("wake_word") is False,
              str(captured.get("cfg", {}).get("wake_word")))

        class FakeRecorder:
            def __init__(self):
                self.started = False
                self.stopped = 0
                self.cancelled = 0
                self.recording = False
                self.started_at = 0.0
                self.last_loud_at = 0.0
                self.loud_seconds = 0.0
                self.size = 16000

            def start(self):
                self.started = True
                self.recording = True
                self.started_at = time.time()
                self.last_loud_at = 0.0
                self.loud_seconds = 0.0

            def stop(self):
                self.stopped += 1
                self.recording = False
                return b"0" * self.size

            def cancel(self):
                self.cancelled += 1
                self.recording = False

        rec = FakeRecorder()
        tasks = []
        walk = SimpleNamespace(
            root=root, cfg=dict(base_cfg), busy=False, recorder=rec,
            run_bg=lambda work, ok, err=None: tasks.append((work, ok, err)),
            set_pet=lambda state: None, submit=lambda *a, **k: None, copy_answer=lambda: None,
            open_settings=lambda: None, close_all=lambda: None, finish_dictation=lambda *a, **k: None,
        )
        wbar = app_mod.InputBar(walk)
        walk.bar = wbar
        wbar.visible = True
        wbar.start_talk(wake=True)
        check("wake turn listens for the question", wbar.recording and wbar.wake_turn
              and "then pause" in wbar.status.cget("text") and wbar._loop_job is not None,
              wbar.status.cget("text"))
        rec.started_at = time.time() - 3.0
        rec.last_loud_at = time.time() - 2.0
        rec.loud_seconds = 0.6
        wbar._hands_free_tick()
        check("wake turn sends the question on a pause", (not wbar.recording) and rec.stopped == 1
              and len(tasks) == 1 and (not wbar.wake_turn), str((wbar.recording, rec.stopped, len(tasks))))
        rec.size = 200
        wbar.start_talk(wake=True)
        wbar.stop_talk()
        check("wake turn asks for the wake word again when too short", (not wbar.recording)
              and "Hey Clicker" in wbar.status.cget("text") and wbar._loop_job is None,
              wbar.status.cget("text"))
        wbar.hide()
    except Exception as exc:
        check("wake word test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_creative_extras():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import gamekit, phone as phone_mod, prompt, tools

    folder = tempfile.mkdtemp(prefix="clicker_extras_")
    cfg = {"allow_files": True, "allow_control": True, "allow_commands": True, "accent": "cyan", "persona": "jarvis"}

    # --- QR code and phone app download ---
    fake_apk = os.path.join(folder, "fake_clicker.apk")
    with open(fake_apk, "wb") as f:
        f.write(b"PK\x03\x04fake-android-app-bytes")
    old_apk_env = os.environ.get("CLICKER_APK")
    os.environ["CLICKER_APK"] = fake_apk
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    pport = sock.getsockname()[1]
    sock.close()

    class Stub:
        def __init__(self):
            self.cfg = {}
            self.busy = False
            self.speaker = object()

        def post(self, fn):
            pass

        def remote_ask(self, text, speaker=None):
            return "ok"

        def cancel_running(self):
            pass

        def open_panel(self):
            pass

    try:
        check("apk path finds the phone app", phone_mod.apk_path() == fake_apk, phone_mod.apk_path())
        link = "https://10.0.0.5:8766/?code=ZX9"
        check("install link points to the same host", phone_mod.install_link(link, "ZX9") == "https://10.0.0.5:8766/app.apk?code=ZX9",
              phone_mod.install_link(link, "ZX9"))
        qr = phone_mod.qr_png("https://10.0.0.5:8766/app.apk?code=ZX9")
        check("install QR code makes a PNG", qr[:8] == b"\x89PNG\r\n\x1a\n" and len(qr) > 200, str(qr[:8]))
        ph = phone_mod.PhoneServer(Stub(), port=pport, code="TEST1", bind="127.0.0.1", https_port=0)
        ph.start()
        try:
            base = "http://127.0.0.1:%d" % pport
            page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
            check("phone page offers the Android app button", "installApp" in page and "/app.apk?code=" in page)
            with urllib.request.urlopen(base + "/app.apk?code=TEST1", timeout=5) as resp:
                body = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                disp = resp.headers.get("Content-Disposition", "")
            check("phone app downloads from the QR link", body == b"PK\x03\x04fake-android-app-bytes"
                  and "android.package-archive" in ctype and "Clicker.apk" in disp, ctype + " " + disp)
            blocked = False
            try:
                urllib.request.urlopen(base + "/app.apk?code=NOPE", timeout=5)
            except urllib.error.HTTPError as exc:
                blocked = exc.code == 403
            check("phone app download needs the code", blocked)
        finally:
            ph.stop()

        root = tk.Tk()
        root.withdraw()
        try:
            shown = []
            fake = SimpleNamespace(
                root=root,
                phone=SimpleNamespace(url="http://10.0.0.5:8765/?code=ZX9", secure_url="https://10.0.0.5:8766/?code=ZX9", code="ZX9"),
                cfg={}, busy=False, phone_win=None, settings_win=None, last_phone_clipboard=None,
                livebar=SimpleNamespace(show=lambda t: shown.append(t), hide=lambda: None),
                bar=SimpleNamespace(hide=lambda: None),
            )
            info = app_mod.phone_link_info(fake)
            check("phone link info has the app download link", info.get("apk") is True
                  and info.get("install") == "https://10.0.0.5:8766/app.apk?code=ZX9"
                  and "Install the Android app: https://10.0.0.5:8766/app.apk?code=ZX9" in info.get("both", ""), str(info))
            win = app_mod.PhoneLinkWindow(fake, copy=False)
            fake.phone_win = win
            root.update()
            check("phone window shows the install QR code", win.qr_photo is not None)
            win.copy_install()
            root.update()
            check("phone window copies the app link", root.clipboard_get() == "https://10.0.0.5:8766/app.apk?code=ZX9",
                  root.clipboard_get())
            win.close()
        finally:
            root.destroy()
    finally:
        if old_apk_env is None:
            os.environ.pop("CLICKER_APK", None)
        else:
            os.environ["CLICKER_APK"] = old_apk_env

    # --- image to 3D ---
    try:
        from PIL import Image
        img_path = os.path.join(folder, "gradient.png")
        im = Image.new("RGB", (32, 24))
        for yy in range(24):
            for xx in range(32):
                im.putpixel((xx, yy), (int(255 * xx / 31), int(255 * yy / 23), 120))
        im.save(img_path)
        relief = os.path.join(folder, "relief")
        out = tools.execute_tool("image_to_3d", {"image": img_path, "path": relief, "grid": 16, "width": 1.0, "height": 0.4}, cfg, None)
        obj_path = relief + ".obj"
        obj_text = open(obj_path, encoding="utf-8").read() if os.path.isfile(obj_path) else ""
        ys = [float(line.split()[2]) for line in obj_text.splitlines() if line.startswith("v ")]
        mtl_text = open(relief + ".mtl", encoding="utf-8").read() if os.path.isfile(relief + ".mtl") else ""
        preview = open(relief + "_preview.html", encoding="utf-8").read() if os.path.isfile(relief + "_preview.html") else ""
        check("image_to_3d makes a colored relief model", "usemtl" in obj_text and "f " in obj_text and len(ys) > 100
              and max(ys) > 0.1 and mtl_text.count("newmtl") >= 2 and "DoubleSide" in preview and "OBJLoader" in preview, out)
        bad_out = tools.execute_tool("image_to_3d", {"image": os.path.join(folder, "missing.png")}, cfg, None)
        check("image_to_3d rejects a missing picture", "failed" in bad_out.lower() or "could not find" in bad_out.lower(), bad_out)
    except Exception as exc:
        check("image_to_3d test block ran", False, repr(exc))

    # --- games from ideas and extra levels ---
    try:
        picks = {
            "a fast car racing game with traffic": "racer",
            "match pairs of cards": "memory",
            "shoot the alien spaceships": "shooter",
            "a retro pixel snake arcade": "retro",
            "a 3d world where I collect coins": "3d_collect",
            "jump over platforms and collect coins": "platformer",
            "a neon cat that dashes across rooftops": "runner",
            "make a neon space cat platformer with pixel art style": "platformer",
            "break the bricks with a paddle": "breakout",
        }
        wrong = {idea: gamekit.kind_from_idea(idea) for idea, kind in picks.items() if gamekit.kind_from_idea(idea) != kind}
        check("game kind comes from the idea words", not wrong, str(wrong))
        idea_folder = os.path.join(folder, "idea_racer")
        out = tools.execute_tool("make_game_from_idea", {"idea": "a fast car racing game with traffic", "folder": idea_folder}, cfg, None)
        lv = open(os.path.join(idea_folder, "levels.js"), encoding="utf-8").read()
        levels = json.loads(lv.split("=", 1)[1].strip().rstrip(";"))
        check("make_game_from_idea builds the game", "road racer" in out and len(levels) == 3 and "road" in levels[0]
              and os.path.isfile(os.path.join(idea_folder, "index.html")), out)
        out = tools.execute_tool("add_game_level", {"folder": idea_folder, "idea": "lava city"}, cfg, None)
        lv = open(os.path.join(idea_folder, "levels.js"), encoding="utf-8").read()
        levels2 = json.loads(lv.split("=", 1)[1].strip().rstrip(";"))
        check("add_game_level adds a themed level", len(levels2) == 4 and "Lava" in levels2[-1].get("name", "")
              and levels2[-1]["goal"] > levels[-1]["goal"], out)
        for kind in gamekit.GAME_KINDS:
            gd = os.path.join(folder, "auto_" + kind)
            gamekit.create_game(kind, gd)
            before = json.loads(open(os.path.join(gd, "levels.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
            result = tools.execute_tool("add_game_level", {"folder": gd}, cfg, None)
            after = json.loads(open(os.path.join(gd, "levels.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
            ok = len(after) == len(before) + 1 and gamekit.kind_from_levels(after) == kind
            if kind == "platformer":
                ok = ok and all(len(row) == 25 for row in after[-1]) and len(after[-1]) == 15
            check("add_game_level " + kind, ok and "Added level" in result, result)
        missing = tools.execute_tool("add_game_level", {"folder": os.path.join(folder, "no_game_here")}, cfg, None)
        check("add_game_level reports a missing game", "failed" in missing.lower(), missing)
        check("new creative tools are in the tool list and prompt", "image_to_3d" in tools.FILE_TOOLS
              and "make_game_from_idea" in tools.FILE_TOOLS and "add_game_level" in tools.FILE_TOOLS
              and "image_to_3d" in prompt.SYSTEM_PROMPT and "make_game_from_idea" in prompt.SYSTEM_PROMPT
              and "add_game_level" in prompt.SYSTEM_PROMPT and "Install Android app" in prompt.SYSTEM_PROMPT)
    except Exception as exc:
        check("game idea test block ran", False, repr(exc))


def test_more_voices():
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import personas

    choices = personas.EDGE_VOICE_CHOICES
    labels = personas.EDGE_VOICE_LABELS
    check("voice list has 50 or more choices", len(choices) >= 50 and len(labels) == len(choices),
          "%d choices, %d labels" % (len(choices), len(labels)))
    missing = [k for k in choices if k not in ("auto", "windows") and k not in personas.EDGE_FOR_KEY]
    bad_ids = [k for k, v in personas.EDGE_FOR_KEY.items() if not str(v).endswith("Neural")]
    check("every voice choice has a neural voice", not missing and not bad_ids, str(missing + bad_ids))
    check("voice choices cover many different voices", len(set(personas.EDGE_FOR_KEY.values())) >= 40,
          len(set(personas.EDGE_FOR_KEY.values())))
    expected = {
        "christopher": "en-US-ChristopherNeural", "eric": "en-US-EricNeural", "roger": "en-US-RogerNeural",
        "steffan": "en-US-SteffanNeural", "ava_multi": "en-US-AvaMultilingualNeural",
        "emma_multi": "en-US-EmmaMultilingualNeural", "andrew_multi": "en-US-AndrewMultilingualNeural",
        "brian_multi": "en-US-BrianMultilingualNeural", "asilia": "en-KE-AsiliaNeural",
        "chilemba": "en-KE-ChilembaNeural", "ezinne": "en-NG-EzinneNeural", "abeo": "en-NG-AbeoNeural",
        "rosa": "en-PH-RosaNeural", "james": "en-PH-JamesNeural", "yan": "en-HK-YanNeural",
        "sam": "en-HK-SamNeural", "imani": "en-TZ-ImaniNeural", "elimu": "en-TZ-ElimuNeural",
        "wayne": "en-SG-WayneNeural", "luke": "en-ZA-LukeNeural", "william": "en-AU-WilliamMultilingualNeural",
        "neerja": "en-IN-NeerjaExpressiveNeural",
    }
    wrong = {k: personas.EDGE_FOR_KEY.get(k) for k, v in expected.items() if personas.EDGE_FOR_KEY.get(k) != v}
    check("new actor and world voices map to real voice ids", not wrong, str(wrong))
    check("new voice labels are clear", "American man - Christopher (deep, steady)" in choices.values()
          and "Kenyan woman - Asilia" in choices.values() and "Nigerian man - Abeo" in choices.values()
          and "Hong Kong woman - Yan" in choices.values())
    check("chosen new voice wins over the assistant style",
          personas.edge_voice({"persona": "sakura", "voice": "christopher"}) == "en-US-ChristopherNeural"
          and personas.edge_voice({"persona": "jarvis", "voice": "asilia"}) == "en-KE-AsiliaNeural")

    root = tk.Tk()
    root.withdraw()
    try:
        captured = {}
        base_cfg = {
            "provider": "gemini", "api_key": "test-key", "base_url": "https://example.invalid/v1",
            "model": "gemini-3.8-flash", "hotkey": "ctrl+alt+space", "voice_hotkey": "ctrl+alt+v",
            "dictate_hotkey": "ctrl+alt+d", "pause_hotkey": "ctrl+alt+p", "persona": "friday",
            "voice": "auto", "accent": "cyan", "custom_instructions": "", "speak": True,
            "allow_control": True, "allow_files": True, "allow_commands": True, "ask_commands": True, "show_pet": True,
        }

        def apply_config(cfg):
            captured["cfg"] = cfg
            return None

        stub = SimpleNamespace(root=root, settings_win=None, cfg=dict(base_cfg), apply_config=apply_config,
                               after_settings_saved=lambda first: None)
        win = app_mod.SettingsWindow(stub, first_run=False)
        stub.settings_win = win
        win.voice_var.set(personas.EDGE_VOICE_CHOICES["christopher"])
        win.save()
        saved = captured.get("cfg", {})
        check("settings saves a new actor voice", saved.get("voice") == "christopher"
              and personas.edge_voice(saved) == "en-US-ChristopherNeural", str(saved.get("voice")))
    except Exception as exc:
        check("more voices test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_phone_games():
    import inspect
    from clicker import automation, gamekit, phone as phone_mod, prompt, tools

    folder = tempfile.mkdtemp(prefix="clicker_phone_games_")
    root = os.path.join(folder, "ClickerGames")
    game_folder = os.path.join(root, "rocket_quest")
    gamekit.create_game("platformer", game_folder, title="Rocket Quest", accent="#22c55e")
    os.makedirs(os.path.join(root, "not_a_game"), exist_ok=True)
    old_env = os.environ.get("CLICKER_GAMES_DIR")
    os.environ["CLICKER_GAMES_DIR"] = root
    try:
        games = phone_mod.list_games()
        check("phone lists Clicker games", len(games) == 1 and games[0]["name"] == "rocket_quest"
              and games[0]["title"] == "Rocket Quest", str(games))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        pport = sock.getsockname()[1]
        sock.close()

        class Stub:
            def __init__(self):
                self.cfg = {}
                self.busy = False
                self.speaker = object()

            def post(self, fn):
                pass

            def remote_ask(self, text, speaker=None):
                return "ok"

            def cancel_running(self):
                pass

            def open_panel(self):
                pass

        def status_of(url):
            try:
                urllib.request.urlopen(url, timeout=5)
                return 200
            except urllib.error.HTTPError as exc:
                return exc.code

        ph = phone_mod.PhoneServer(Stub(), port=pport, code="TEST1", bind="127.0.0.1", https_port=0)
        ph.start()
        try:
            base = "http://127.0.0.1:%d" % pport
            page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
            check("phone page has the My games button", 'id="gamesBtn"' in page and "/games?code=" in page)
            check("phone page has a Make a game button", 'id="makeGameBtn"' in page and "&make=1" in page)
            check("phone page has a Phone control panel", all(s in page for s in (
                'id="phoneControlBtn"', 'id="phoneCtl"', 'id="pcAccess"', 'id="pcOverlay"',
                'id="pcShow"', 'openPhoneControlSettings', 'showPhoneBubble', 'Android.listApps')))
            check("phone control page describes permissions and limits", all(s in page for s in (
                "Accessibility", "Display over other apps", "Google Play", "cannot make payments")))
            listing = urllib.request.urlopen(base + "/games?code=TEST1", timeout=5).read().decode("utf-8", "replace")
            check("phone games page lists the game", "Rocket Quest" in listing
                  and "/games/TEST1/rocket_quest/index.html" in listing, listing[:160])
            check("phone games page has make form, open and install buttons, and APK steps",
                  all(s in listing for s in ('id="idea"', 'id="make"', 'Make my game on PC', 'Open on this phone',
                                             'Install on phone', '/app.apk?code=TEST1', 'Clicker Android app',
                                             'Copy phone link', 'Documents\\ClickerGames')))
            check("phone games page has a remake form and remake buttons",
                  all(s in listing for s in ('id="remakeCard"', 'id="remakeSource"', 'id="remakeTitle"',
                                             'id="remakeIdea"', 'id="remake"', 'Remake as my own',
                                             'Make my remake on PC', 'data-remake="rocket_quest"',
                                             '/api/games/remake')))
            game_page = urllib.request.urlopen(base + "/games/TEST1/rocket_quest/index.html", timeout=5).read().decode("utf-8", "replace")
            levels = urllib.request.urlopen(base + "/games/TEST1/rocket_quest/levels.js", timeout=5).read().decode("utf-8", "replace")
            check("phone serves the game files to play", "Rocket Quest" in game_page and "CLICKER_LEVELS" in levels,
                  game_page[:80])
            check("phone game page has one-tap install support", all(s in game_page for s in (
                'rel="manifest"', "sw.js", "Install game", "beforeinstallprompt", "serviceWorker")))
            manifest = json.loads(urllib.request.urlopen(
                base + "/games/TEST1/rocket_quest/manifest.webmanifest", timeout=5).read().decode("utf-8"))
            sw = urllib.request.urlopen(base + "/games/TEST1/rocket_quest/sw.js", timeout=5).read().decode("utf-8")
            check("game has install manifest and service worker", manifest.get("display") == "standalone"
                  and manifest.get("start_url") == "/games/TEST1/rocket_quest/index.html"
                  and manifest.get("name") == "Rocket Quest" and "fetch" in sw, str(manifest))
            payload = json.dumps({"code": "TEST1", "idea": "a cat runner that dashes across rooftops",
                                  "title": "Cat Dash"}).encode("utf-8")
            req = urllib.request.Request(base + "/api/make_game", data=payload,
                                         headers={"Content-Type": "application/json"}, method="POST")
            built = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
            saved_folder = built.get("game", {}).get("folder", "")
            check("phone makes a game and keeps it saved on the PC", built.get("ok")
                  and built["game"]["title"] == "Cat Dash"
                  and os.path.isfile(os.path.join(root, "cat-dash", "index.html"))
                  and os.path.realpath(saved_folder).startswith(os.path.realpath(root))
                  and built["game"]["open"] == "/games/TEST1/cat-dash/index.html"
                  and built["game"]["install"].endswith("?install=1"), str(built))
            built_page = urllib.request.urlopen(base + built["game"]["open"], timeout=5).read().decode("utf-8", "replace")
            check("built game opens on the phone with install option", "Cat Dash" in built_page
                  and 'rel="manifest"' in built_page and "Install game" in built_page)
            remake_payload = json.dumps({"code": "TEST1", "source": "rocket_quest", "title": "Star Hopper",
                                         "idea": "space version with faster jumps"}).encode("utf-8")
            remake_req = urllib.request.Request(base + "/api/games/remake", data=remake_payload,
                                                headers={"Content-Type": "application/json"}, method="POST")
            remade = json.loads(urllib.request.urlopen(remake_req, timeout=30).read().decode("utf-8"))
            remade_folder = os.path.join(root, "star-hopper")
            remade_levels = gamekit.read_levels_file(remade_folder) if os.path.isfile(os.path.join(remade_folder, "levels.js")) else []
            remade_page = ""
            if remade.get("game", {}).get("open"):
                remade_page = urllib.request.urlopen(base + remade["game"]["open"], timeout=5).read().decode("utf-8", "replace")
            remake_path = os.path.join(remade_folder, "remix.txt")
            remix_note = open(remake_path, encoding="utf-8").read() if os.path.isfile(remake_path) else ""
            check("phone remakes a saved game as the user's own new version", remade.get("ok")
                  and remade["game"]["title"] == "Star Hopper"
                  and remade["game"]["source"] == "Rocket Quest"
                  and remade["game"]["name"] == "star-hopper"
                  and remade["game"]["levels"] > len(gamekit.read_levels_file(game_folder))
                  and remade["game"]["open"] == "/games/TEST1/star-hopper/index.html"
                  and "Star Hopper" in remade_page
                  and "Rocket Quest" in remix_note and "space version" in remix_note,
                  str(remade) + " levels=" + str(len(remade_levels)))
            remake_bad = urllib.request.Request(base + "/api/games/remake",
                                               data=json.dumps({"code": "TEST1", "source": "missing game"}).encode("utf-8"),
                                               headers={"Content-Type": "application/json"}, method="POST")
            try:
                urllib.request.urlopen(remake_bad, timeout=5)
                remake_bad_code = 200
            except urllib.error.HTTPError as exc:
                remake_bad_code = exc.code
            check("phone remake gives a clear error for a missing game", remake_bad_code == 400, str(remake_bad_code))
            out = tools.execute_tool("remake_game", {"source": "Star Hopper", "title": "Ultra Cat",
                                                     "idea": "faster levels with a boss"},
                                     {"allow_files": True}, None)
            ultra_folder = os.path.join(root, "ultra-cat")
            check("remake_game tool makes a remake from the PC by title", "Ultra Cat" in out
                  and "Star Hopper" in out and "fresh code" in out
                  and os.path.isfile(os.path.join(ultra_folder, "index.html"))
                  and os.path.isfile(os.path.join(ultra_folder, "remix.txt")), out)
            out_off = tools.execute_tool("remake_game", {"source": "Star Hopper"}, {"allow_files": False}, None)
            check("remake_game tool respects the file access switch", "File access is turned off" in out_off, out_off)
            check("remake_game schema and prompt explain remakes as the user's own",
                  "remake_game" in [t["function"]["name"] for t in tools.tool_schemas()]
                  and "37. Remaking games as the user's own" in prompt.SYSTEM_PROMPT
                  and "never copy logos" in prompt.SYSTEM_PROMPT.lower()
                  and "Remake as my own" in open("README.md", encoding="utf-8").read())
            bad_req = urllib.request.Request(base + "/api/make_game",
                                             data=json.dumps({"code": "NOPE", "idea": "a snake game"}).encode("utf-8"),
                                             headers={"Content-Type": "application/json"}, method="POST")
            try:
                urllib.request.urlopen(bad_req, timeout=5)
                bad_make = 200
            except urllib.error.HTTPError as exc:
                bad_make = exc.code
            check("making a game from the phone needs the code", bad_make == 403, str(bad_make))
            codes = (status_of(base + "/games?code=NOPE"),
                     status_of(base + "/games/TEST1/rocket_quest/nope.js"),
                     status_of(base + "/games/TEST1/other/index.html"),
                     status_of(base + "/games/TEST1/rocket_quest/%2e%2e/%2e%2e/secret.txt"))
            check("phone games need the code and stay in their folder", codes == (403, 404, 404, 403), str(codes))
        finally:
            ph.stop()
    finally:
        if old_env is None:
            os.environ.pop("CLICKER_GAMES_DIR", None)
        else:
            os.environ["CLICKER_GAMES_DIR"] = old_env

    calls = []
    orig_press = tools.automation.press_key
    tools.automation.press_key = lambda keys, hold=0.0: calls.append((keys, hold))
    try:
        out = tools.execute_tool("press_key", {"keys": "d", "hold": 1.5},
                                 {"allow_control": True, "allow_files": True}, None)
    finally:
        tools.automation.press_key = orig_press
    schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "press_key"), {})
    props = schema.get("function", {}).get("parameters", {}).get("properties", {})
    check("press_key can hold a key for PC games", "hold" in inspect.signature(automation.press_key).parameters
          and calls == [("d", 1.5)] and "Held d for 1.5" in out and "hold" in props, out)
    check("prompt explains phone games and phone limits", "My games" in prompt.SYSTEM_PROMPT
          and "Make a game" in prompt.SYSTEM_PROMPT and "Install on phone" in prompt.SYSTEM_PROMPT
          and "Clicker Android app can open any installed app" in prompt.SYSTEM_PROMPT
          and "floating Clicker bubble" in prompt.SYSTEM_PROMPT
          and "cannot make payments" in prompt.SYSTEM_PROMPT
          and "earn rewards" in prompt.SYSTEM_PROMPT and "use press_key with hold" in prompt.SYSTEM_PROMPT)


def test_android_wrapper():
    base = os.path.dirname(os.path.abspath(__file__))
    manifest = open(os.path.join(base, "android", "AndroidManifest.xml"), encoding="utf-8").read()
    java = open(os.path.join(base, "android", "java", "com", "clicker", "app", "MainActivity.java"), encoding="utf-8").read()
    setup = open(os.path.join(base, "android", "assets", "setup.html"), encoding="utf-8").read()
    import re as _re
    perms = _re.findall(r'android:name="(android\.permission\.[A-Z_]+)"', manifest)
    check("android manifest asks for the needed phone permissions", perms == [
        "android.permission.INTERNET", "android.permission.QUERY_ALL_PACKAGES",
        "android.permission.SYSTEM_ALERT_WINDOW", "android.permission.READ_CALL_LOG",
        "android.permission.READ_PHONE_STATE", "android.permission.READ_CONTACTS",
        "android.permission.CALL_PHONE"], str(perms))
    check("android manifest registers the phone control service", all(s in manifest for s in (
        "ClickerAccessibilityService", "android.permission.BIND_ACCESSIBILITY_SERVICE",
        "android.accessibilityservice.AccessibilityService", "@xml/clicker_accessibility",
        "android.intent.category.LAUNCHER")))
    check("android wrapper keeps a local-only certificate rule", "isLocalUrl" in java and "handler.proceed()" in java
          and "handler.cancel()" in java and "setAllowFileAccess" not in java)
    check("android speech bridge ignores stale speech events", all(s in java for s in (
        "currentUtteranceId", "speakFinishedFor", "onStop(String id, boolean interrupted)", "ttsFailed", "finishActivity(REQ_LISTEN)")))
    check("android setup text matches app voice support", "work on either link" in setup and "secure https link" in setup)
    standalone_path = os.path.join(base, "android", "assets", "standalone.html")
    standalone = open(standalone_path, encoding="utf-8").read() if os.path.isfile(standalone_path) else ""
    check("android setup offers phone-only mode and PC connect",
          "Use Clicker on this phone" in setup and "openStandalone" in setup
          and "ClickerAndroid.connect" in setup and "ClickerAndroid.openStandalone" in setup)
    check("android app works on the phone by itself",
          all(s in standalone for s in ("Clicker Free", "Freebuff AI", "ChatGPT", "Claude / Anthropic", "DeepSeek",
                                        "Gemini", "Any AI", "api.anthropic.com/v1/", "api.deepseek.com/v1",
                                        "window.clickerAiReply", "A.aiPost(", "phoneStats",
                                        "listApps", "openPhonePanel", "openApp", "readScreen",
                                        "savePhoneConfig", "getPhoneConfig"))
          and all(s in java for s in ("standalone.html", "aiPost(", "doAiPost(", "getPhoneConfig",
                                      "savePhoneConfig(", "openStandalone(", "connectSaved(", "onReceivedError(",
                                      "getPhoneConfig", "friendlyAiError"))
          and 'android:versionName="3.5.11"' in manifest)
    check("android free chat falls back to other no-key services",
          all(s in standalone for s in ("ai-gateway.kilo.ai", "oai.endpoints.kepler.ai.cloud.ovh.net",
                                        "upstage/solar-mini-4-5-free", "freeBackups", "freeIndex")))
    service_path = os.path.join(base, "android", "java", "com", "clicker", "app", "ClickerAccessibilityService.java")
    service = open(service_path, encoding="utf-8").read() if os.path.isfile(service_path) else ""
    axml_path = os.path.join(base, "android", "res", "xml", "clicker_accessibility.xml")
    axml = open(axml_path, encoding="utf-8").read() if os.path.isfile(axml_path) else ""
    check("android phone control reads screens and taps", all(s in service for s in (
        "getRootInActiveWindow", "dispatchGesture", "GLOBAL_ACTION_BACK", "GLOBAL_ACTION_HOME", "screenJson"))
          and "canRetrieveWindowContent=\"true\"" in axml and "canPerformGestures=\"true\"" in axml
          and "flagRetrieveInteractiveWindows" in axml)
    check("android app can open any installed app and show a floating bubble", "QUERY_ALL_PACKAGES" in manifest
          and all(s in java for s in (
        "queryIntentActivities", "getLaunchIntentForPackage", "openApp(",
        "listApps()", "TYPE_APPLICATION_OVERLAY", "showPhoneBubble", "FLAG_NOT_FOCUSABLE",
        "openPhoneControlSettings", "readScreen(", "phoneBack(", "phoneHome(", "ClickerAccessibilityService.tap")))


def test_tutorial_profile():
    from clicker import ai as ai_mod
    from clicker import app as app_mod
    from clicker import memory, personas, prompt, tutorial
    from clicker import wake as wake_mod

    gemini = {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "api_key": "test-key"}
    orig_local_avail = ai_mod.local_stt_available
    ai_mod.local_stt_available = lambda cfg=None: False
    try:
        check("voice helper checks the Gemini key", ai_mod.can_transcribe(gemini)
              and not ai_mod.can_transcribe({"base_url": "http://localhost:11434/v1", "api_key": "k"})
              and not ai_mod.can_transcribe({"base_url": gemini["base_url"], "api_key": ""}))
    finally:
        ai_mod.local_stt_available = orig_local_avail
    check("wake phrase also accepts Jarvis", wake_mod.match_wake("Hey Jarvis, open Notepad") == (True, "open Notepad")
          and wake_mod.match_wake("hey jarvis")[0] and not wake_mod.match_wake("Jarvis is a name")[0])
    names = [tutorial.extract_name("My name is Alex and I love games."), tutorial.extract_name("Call me Lady Bear, please"),
             tutorial.extract_name("I'm Sam."), tutorial.extract_name("Alex"), tutorial.extract_name("I am ready")]
    check("welcome chat takes a name from natural speech", names == ["Alex", "Lady Bear", "Sam", "Alex", ""], str(names))

    folder = tempfile.mkdtemp(prefix="clicker_tutorial_")
    store = memory.MemoryStore(os.path.join(folder, "memory.json"))
    check("new welcome chat is pending", tutorial.tutorial_pending(store) and tutorial.first_step(store) == "name")
    check("welcome chat saves the name", tutorial.save_answer(store, "name", "My name is Alex and I like games.") == "Alex"
          and store.profile().get("name") == "Alex" and tutorial.first_step(store) == "plans")
    tutorial.save_answer(store, "plans", "I am building a space game and learning to stream.")
    tutorial.finish(store)
    reloaded = memory.MemoryStore(os.path.join(folder, "memory.json"))
    check("welcome chat saves plans and finishes", reloaded.profile().get("tutorial_done") is True
          and "space game" in reloaded.profile().get("plans", "") and not tutorial.tutorial_pending(reloaded)
          and tutorial.first_step(reloaded) is None and any("Alex" in f for f in reloaded.list_facts()))
    words = tutorial.question("name", speaker="Jarvis")
    check("welcome chat asks name and plans", "who am I talking to" in words and "name" in words
          and "plans" in tutorial.question("plans", name="Alex") and "Alex" in tutorial.question("plans", name="Alex"))
    check("welcome chat explains listening and key limits", "Hey Clicker" in tutorial.question("done", name="Alex", wake_ready=True)
          and "Hey Jarvis" in tutorial.question("done", name="Alex", wake_ready=True)
          and "Gemini key" in tutorial.question("done", name="Alex", wake_ready=False))
    sys_prompt = personas.persona_prompt({"persona": "jarvis"}, store=store)
    check("assistant prompt knows name and plans", "name is Alex" in sys_prompt and "space game" in sys_prompt,
          sys_prompt[:400])

    class FakeBar:
        def __init__(self):
            self.visible = False
            self.recording = False
            self.status = ""
            self.started = []

        def show(self):
            self.visible = True

        def set_status(self, text, error=False):
            self.status = text

        def clear_text(self):
            pass

        def start_talk(self, wake=False):
            self.started.append(wake)

    class FakeOverlay:
        def __init__(self):
            self.shown = []

        def show(self, text, points):
            self.shown.append(text)

    fake = object.__new__(app_mod.ClickerApp)
    fake.cfg = {"speak": False, "wake_word": False, "persona": "jarvis",
                "base_url": gemini["base_url"], "api_key": gemini["api_key"]}
    fake.store = memory.MemoryStore(os.path.join(folder, "app_memory.json"))
    fake.tutorial_step = None
    fake.busy = False
    fake.panel_win = None
    fake.bar = FakeBar()
    fake.overlay = FakeOverlay()
    fake.spoken = []
    fake.speak_text = lambda text, with_pet=True, speaker=None, on_done=None: (
        fake.spoken.append(text), on_done() if on_done else None)
    wake_restarts = []
    fake.restart_wake_listener = lambda: wake_restarts.append(True)
    saved_cfg = []
    orig_save = app_mod.save_config
    app_mod.save_config = lambda cfg: saved_cfg.append(dict(cfg))
    try:
        app_mod.ClickerApp.start_tutorial(fake)
    finally:
        app_mod.save_config = orig_save
    check("welcome chat turns voice and listening on", fake.cfg.get("speak") is True and fake.cfg.get("wake_word") is True
          and bool(saved_cfg) and saved_cfg[-1].get("wake_word") is True and wake_restarts == [True],
          str((fake.cfg, saved_cfg, wake_restarts)))
    check("welcome chat asks who you are and listens", fake.tutorial_step == "name" and fake.bar.visible
          and "who am I talking to" in fake.spoken[0] and fake.bar.started == [True],
          str((fake.tutorial_step, fake.spoken, fake.bar.started)))
    app_mod.ClickerApp._tutorial_answer(fake, "My name is Alex")
    check("welcome chat next asks plans", fake.tutorial_step == "plans" and fake.store.profile().get("name") == "Alex"
          and len(fake.spoken) == 2 and "plans" in fake.spoken[1] and "Alex" in fake.spoken[1])
    app_mod.ClickerApp._tutorial_answer(fake, "I want to make games and stream.")
    check("welcome chat finishes and keeps listening on", fake.tutorial_step is None
          and fake.store.profile().get("tutorial_done") is True and "Hey Clicker" in fake.spoken[-1]
          and "Welcome chat done" in fake.bar.status)
    app_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clicker", "app.py"), encoding="utf-8").read()
    check("settings has a welcome tutorial button", 'text="Welcome tutorial"' in app_src
          and "def replay_tutorial" in app_src and "tutorial_step" in app_src)
    check("prompt states free app and real key limits", "no daily limit made by the app" in prompt.SYSTEM_PROMPT
          and "error 429" in prompt.SYSTEM_PROMPT and "Never promise unlimited use" in prompt.SYSTEM_PROMPT)


def test_uncensored_mode():
    from types import SimpleNamespace
    from clicker import app as app_mod, config, personas, prompt, theme

    check("uncensored mode is off by default", config.default_config().get("uncensored") is False)
    info = config.PROVIDERS.get("ollama_uncensored", {})
    check("ollama abliterated provider is listed", info.get("model") == "abliterant/qwen3.5-rana:9b"
          and info.get("needs_key") is False and "uncensored" in info.get("label", "").lower()
          and "tools" in info.get("label", "").lower() and "11434" in info.get("base_url", ""), str(info))
    check("uncensored prompt only turns on with the setting", personas.uncensored_prompt({}) == ""
          and "Uncensored mode is ON" in personas.uncensored_prompt({"uncensored": True})
          and "mature themes" in personas.uncensored_prompt({"uncensored": True})
          and "sexual content involving minors" in personas.uncensored_prompt({"uncensored": True}))
    plain = personas.persona_prompt({"persona": "jarvis"})
    free = personas.persona_prompt({"persona": "jarvis", "uncensored": True})
    check("uncensored prompt joins the assistant prompt", "Uncensored mode is ON" not in plain
          and "Uncensored mode is ON" in free and "You are Jarvis" in free)
    check("prompt explains uncensored mode and provider filters", "34. Uncensored mode" in prompt.SYSTEM_PROMPT
          and "provider's own filter" in prompt.SYSTEM_PROMPT and "Ollama uncensored provider" in prompt.SYSTEM_PROMPT)

    root = tk.Tk()
    root.withdraw()
    try:
        captured = {}
        base_cfg = {
            "provider": "gemini", "api_key": "test-key", "base_url": "https://example.invalid/v1",
            "model": "gemini-3.8-flash", "hotkey": "ctrl+alt+space", "voice_hotkey": "ctrl+alt+v",
            "dictate_hotkey": "ctrl+alt+d", "pause_hotkey": "ctrl+alt+p", "persona": "jarvis",
            "voice": "auto", "accent": "cyan", "custom_instructions": "", "speak": True,
            "allow_control": True, "allow_files": True, "allow_commands": True, "ask_commands": True, "show_pet": True,
        }

        def apply_config(cfg):
            captured["cfg"] = cfg
            return None

        stub = SimpleNamespace(root=root, settings_win=None, cfg=dict(base_cfg), apply_config=apply_config,
                               after_settings_saved=lambda first: None)
        win = app_mod.SettingsWindow(stub, first_run=False)
        stub.settings_win = win
        uncensored_label = config.PROVIDERS["ollama_uncensored"]["label"]
        win.provider_var.set(uncensored_label)
        win.provider_changed(uncensored_label)
        check("ollama abliterated choice fills the model and mode", win.model_var.get() == "abliterant/qwen3.5-rana:9b"
              and win.url_var.get() == "http://localhost:11434/v1" and win.uncensored_var.get() is True,
              str((win.model_var.get(), win.url_var.get(), win.uncensored_var.get())))
        win.save()
        saved = captured.get("cfg", {})
        check("settings saves uncensored mode and provider", saved.get("uncensored") is True
              and saved.get("provider") == "ollama_uncensored" and saved.get("model") == "abliterant/qwen3.5-rana:9b",
              str(saved.get("provider")) + " " + str(saved.get("model")))
    except Exception as exc:
        check("uncensored settings test block ran", False, repr(exc))
    finally:
        root.destroy()


def test_github_repo():
    import subprocess
    from types import SimpleNamespace
    from clicker import github_tools as gh, prompt, tools

    refs = [gh.parse_repo_ref("my-game", "alex"), gh.parse_repo_ref("https://github.com/owner/repo.git"),
            gh.parse_repo_ref("git@github.com:owner/repo.git"), gh.parse_repo_ref("owner/repo")]
    check("github parses repo names and links", refs == [("alex", "my-game"), ("owner", "repo"),
          ("owner", "repo"), ("owner", "repo")], str(refs))
    check("github errors tell login and permission plainly",
          "login is needed" in gh._api_error_text(401, {}).lower()
          and "permission is needed" in gh._api_error_text(403, {}).lower()
          and "no permission" in gh._api_error_text(404, {}).lower()
          and "already exists" in gh._api_error_text(422, {"message": "Repository creation failed: name already exists"}).lower())
    check("git push errors never suggest force pushing", "will not force push" in gh._git_error(
          SimpleNamespace(stderr="! [rejected] main -> main (non-fast-forward)", stdout=""), "push")
          and "login or permission" in gh._git_error(
          SimpleNamespace(stderr="fatal: Authentication failed", stdout=""), "push").lower())

    folder = tempfile.mkdtemp(prefix="clicker_github_")
    with open(os.path.join(folder, ".env"), "w", encoding="utf-8") as f:
        f.write("SECRET=1\n")
    with open(os.path.join(folder, ".env.example"), "w", encoding="utf-8") as f:
        f.write("EXAMPLE=1\n")
    with open(os.path.join(folder, "readme.txt"), "w", encoding="utf-8") as f:
        f.write("hello\n")
    issues = gh._secret_issues(folder)
    check("github blocks private files but not examples", any(".env" == os.path.basename(x) or x.endswith(": .env") or ": .env" in x for x in issues)
          and not any(".env.example" in x for x in issues) and len(issues) == 1, str(issues))

    calls = []
    orig_check, orig_api, orig_git, orig_remote = gh.check_login, gh.api_request, gh._git, gh._remote_sha
    orig_git_available = gh._git_available
    gh._git_available = lambda: True
    gh.check_login = lambda: {"ok": True, "login": "testuser", "token": "test-token", "error": ""}

    def fake_api(method, path, token, payload=None, timeout=30):
        calls.append((method, path))
        if method == "GET" and path.startswith("/repos/testuser/demo"):
            return 200, {"html_url": "https://github.com/testuser/demo"}
        return 404, {"message": "Not Found"}

    gh.api_request = fake_api
    try:
        msgs = []
        out = gh.github_create(folder, "testuser/demo", confirm=lambda m: msgs.append(m) or True)
        check("github create blocks private files before any GitHub call", "Stopped before creating" in out
              and ".env" in out and calls == [] and not msgs, out)
        os.remove(os.path.join(folder, ".env"))
        out = gh.github_create(folder, "testuser/demo", confirm=lambda m: False)
        check("github create asks first and stops on no", "did not confirm" in out and calls == [], out)
        gh.check_login = lambda: {"ok": False, "login": "", "token": "",
                                  "error": "GitHub is not signed in for git on this PC. Run: git credential-manager github login."}
        out = gh.github_create(folder, "testuser/demo", confirm=lambda m: True)
        check("github create says plainly when login is needed", "cannot create the repo yet" in out
              and "credential-manager github login" in out, out)
        gh.check_login = lambda: {"ok": True, "login": "testuser", "token": "test-token", "error": ""}

        repo_dir = os.path.join(folder, "project")
        os.makedirs(repo_dir)
        with open(os.path.join(repo_dir, "app.txt"), "w", encoding="utf-8") as f:
            f.write("first\n")
        subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(["git", "add", "-A"], cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(["git", "commit", "-m", "First"], cwd=repo_dir, capture_output=True, text=True)
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/testuser/demo.git"], cwd=repo_dir, capture_output=True, text=True)
        with open(os.path.join(repo_dir, "app.txt"), "w", encoding="utf-8") as f:
            f.write("second\n")
        push_calls = []

        def fake_git(args, cwd=None, timeout=90, input_text=None):
            if list(args)[:3] == ["push", "-u", "origin"]:
                push_calls.append(list(args))
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return orig_git(args, cwd=cwd, timeout=timeout, input_text=input_text)

        gh._git = fake_git
        gh._remote_sha = lambda path, branch: subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True).stdout.strip()
        confirm_msgs = []
        out = gh.github_update(repo_dir, repo="testuser/demo", message="Add second line",
                               confirm=lambda m: confirm_msgs.append(m) or True)
        check("github update commits, pushes and verifies", "Updated GitHub repo testuser/demo" in out
              and "matches GitHub" in out and "will not force push" in confirm_msgs[0]
              and push_calls == [["push", "-u", "origin", "main"]], out)
        head_msg = subprocess.run(["git", "log", "-1", "--pretty=%s"], cwd=repo_dir,
                                  capture_output=True, text=True).stdout.strip()
        check("github update uses the commit message", head_msg == "Add second line", head_msg)
        out = gh.github_update(repo_dir, repo="testuser/demo", confirm=lambda m: True)
        check("github update with no changes stays safe", "already up to date" in out, out)
        out = gh.github_update(repo_dir, repo="other/repo", confirm=lambda m: True)
        check("github update refuses a different remote", "already pushes to" in out, out)
        with open(os.path.join(repo_dir, ".env"), "w", encoding="utf-8") as f:
            f.write("SECRET=1\n")
        seen = []
        out = gh.github_update(repo_dir, repo="testuser/demo", confirm=lambda m: seen.append(m) or True)
        check("github update blocks a new private file", "Stopped before commit" in out and ".env" in out and not seen, out)
        os.remove(os.path.join(repo_dir, ".env"))
    except Exception as exc:
        check("github test block ran", False, repr(exc))
    finally:
        gh.check_login, gh.api_request, gh._git, gh._remote_sha = orig_check, orig_api, orig_git, orig_remote
        gh._git_available = orig_git_available
    out = tools.execute_tool("github_repo", {"action": "status"}, {"allow_commands": False}, None)
    check("github tool is wired and respects command switch", "Running commands is turned off" in out, out)
    schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "github_repo"), {})
    desc = schema.get("function", {}).get("description", "")
    check("github tool lists safe actions", all(s in desc for s in ("status", "create", "update", "confirm", "force push"))
          and "github_repo" in prompt.SYSTEM_PROMPT and "git credential-manager github login" in prompt.SYSTEM_PROMPT)


def test_self_running_missions():
    from types import SimpleNamespace
    from clicker import app as app_mod, autonomy, memory, prompt, tools

    folder = tempfile.mkdtemp(prefix="clicker_missions_")
    old_env = os.environ.get("CLICKER_MISSIONS")
    os.environ["CLICKER_MISSIONS"] = os.path.join(folder, "missions.json")
    try:
        entry = autonomy.create("Build a small game and share the link")
        check("mission is saved", bool(entry.get("id")) and entry.get("status") == "active"
              and autonomy.get(entry["id"])["goal"].startswith("Build a small game")
              and autonomy.active_mission()["id"] == entry["id"])
        words = autonomy.next_prompt(entry)
        check("mission prompt asks to keep going and mark the end", entry["goal"] in words
              and "[MISSION_DONE]" in words and "[MISSION_BLOCKED]" in words and "Round: 1" in words)
        state, clean = autonomy.parse_result("All done. [MISSION_DONE]")
        check("mission done marker is parsed and removed", state == "done" and clean == "All done.", repr((state, clean)))
        state, clean = autonomy.parse_result("Please sign in to YouTube. [MISSION_BLOCKED]")
        check("mission blocked marker is parsed and removed", state == "blocked" and "sign in" in clean
              and "MISSION" not in clean, repr((state, clean)))
        state, clean = autonomy.parse_result("Next step is drawing the art.")
        check("mission without marker continues", state == "continue" and "drawing" in clean)
        autonomy.set_status(entry["id"], "done", "Checked.")

        class FakeBar:
            def __init__(self):
                self.status = ""
            def set_status(self, text, error=False):
                self.status = text
        class FakeRoot:
            def __init__(self):
                self.afters = []
            def after(self, delay, fn):
                self.afters.append((delay, fn))

        fake = object.__new__(app_mod.ClickerApp)
        fake.cfg = {"persona": "jarvis"}
        fake.store = memory.MemoryStore(os.path.join(folder, "memory.json"))
        fake.busy = False
        fake.tutorial_step = None
        fake.settings_win = None
        fake.closed_by_user = False
        fake.panel_win = None
        fake._mission_id = ""
        fake._mission_errors = 0
        fake.bar = FakeBar()
        fake.root = FakeRoot()
        fake.started = []
        fake.start_task = lambda text, prompt_bar=True, kind="ask", routine_id=None: fake.started.append(
            (text, prompt_bar, kind))
        mid = autonomy.create("Make a poster and save it")["id"]
        out = app_mod.ClickerApp.begin_mission(fake, mid)
        check("mission begins round one", "running" in out and fake._mission_id == mid
              and len(fake.started) == 1 and fake.started[0][1] is False and fake.started[0][2] == "mission"
              and "Make a poster" in fake.started[0][0] and autonomy.get(mid)["round"] == 1, str(fake.started))
        app_mod.ClickerApp._mission_round_done(fake, "continue", "First draft saved.")
        check("mission continues to another round", autonomy.get(mid)["status"] == "active"
              and autonomy.get(mid)["last_result"] == "First draft saved." and fake._mission_id == mid
              and len(fake.root.afters) == 1 and fake.root.afters[0][1].__name__ == "_mission_tick",
              str(fake.root.afters))
        fake.root.afters[0][1]()
        check("next mission round starts itself", len(fake.started) == 2 and autonomy.get(mid)["round"] == 2)
        app_mod.ClickerApp._mission_round_done(fake, "done", "Poster is ready.")
        check("mission stops when done", autonomy.get(mid)["status"] == "done" and fake._mission_id == ""
              and autonomy.active_mission() is None and "done" in fake.bar.status.lower())

        mid2 = autonomy.create("Fix my project folder")["id"]
        app_mod.ClickerApp.begin_mission(fake, mid2)
        app_mod.ClickerApp._mission_round_done(fake, "blocked", "Please sign in first.")
        check("mission stops and tells the user when blocked", autonomy.get(mid2)["status"] == "blocked"
              and "needs you" in fake.bar.status.lower())
        mid3 = autonomy.create("Keep improving my game")["id"]
        app_mod.ClickerApp.begin_mission(fake, mid3)
        app_mod.ClickerApp._mission_round_failed(fake, "network down 1")
        check("mission retries after one error", fake._mission_id == mid3 and autonomy.get(mid3)["errors"] == 1)
        app_mod.ClickerApp._mission_round_failed(fake, "network down 2")
        app_mod.ClickerApp._mission_round_failed(fake, "network down 3")
        check("mission stops after three errors in a row", fake._mission_id == ""
              and autonomy.get(mid3)["status"] == "blocked")
        mid4 = autonomy.create("Draw a robot")["id"]
        app_mod.ClickerApp.begin_mission(fake, mid4)
        app_mod.ClickerApp._mission_cancelled(fake)
        check("stopping the bar pauses the mission", autonomy.get(mid4)["status"] == "paused" and fake._mission_id == "")
        app_mod.ClickerApp.begin_mission(fake, mid4)
        check("paused mission can resume", autonomy.get(mid4)["status"] == "active" and fake._mission_id == mid4)
        out = app_mod.ClickerApp.stop_mission(fake, mid4)
        check("mission can be stopped", "Stopped mission" in out and autonomy.get(mid4)["status"] == "stopped"
              and fake._mission_id == "")

        cfg = {"allow_control": True, "allow_files": True, "allow_commands": True}
        hooks = SimpleNamespace(app=None)
        out = tools.execute_tool("mission", {"action": "start", "goal": "Make a short story and save it"}, cfg, hooks)
        check("mission tool starts and saves a mission", "Saved mission" in out and any(
            m.get("goal") == "Make a short story and save it" for m in autonomy.list_missions()), out)
        out = tools.execute_tool("mission", {"action": "list"}, cfg, hooks)
        check("mission tool lists missions", "Missions:" in out and "Make a short story" in out, out)
        schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "mission"), {})
        desc = schema.get("function", {}).get("description", "")
        check("mission tool and prompt describe self-running work", all(word in desc for word in (
            "self-running", "round", "pause", "resume", "stop")) and "35. Self-running missions" in prompt.SYSTEM_PROMPT
              and "[MISSION_DONE]" in prompt.SYSTEM_PROMPT and "[MISSION_BLOCKED]" in prompt.SYSTEM_PROMPT)
    except Exception as exc:
        check("mission test block ran", False, repr(exc))
    finally:
        if old_env is None:
            os.environ.pop("CLICKER_MISSIONS", None)
        else:
            os.environ["CLICKER_MISSIONS"] = old_env


def test_daily_schedule():
    from datetime import datetime
    from types import SimpleNamespace
    from clicker import memory, phone as phone_mod, prompt

    due = memory.next_scheduled_due("09:00", "daily", now=datetime(2026, 12, 19, 10, 30))
    check("daily task after its time runs tomorrow", due == datetime(2026, 12, 20, 9, 0), str(due))
    due = memory.next_scheduled_due("21:30", "daily", now=datetime(2026, 12, 19, 10, 30))
    check("daily task later today runs today", due == datetime(2026, 12, 19, 21, 30), str(due))
    due = memory.next_scheduled_due("09:00", "weekdays", now=datetime(2026, 12, 18, 10, 0))
    check("weekday task after Friday morning waits for Monday", due == datetime(2026, 12, 21, 9, 0), str(due))
    due = memory.next_scheduled_due("7:30 pm", "none", now=datetime(2026, 12, 19, 10, 0))
    check("once task reads am and pm times", due == datetime(2026, 12, 19, 19, 30), str(due))
    due = memory.next_scheduled_due("09:00", "weekly", date_text="2026-12-25", now=datetime(2026, 12, 19, 10, 0))
    check("weekly task can start on a chosen date", due == datetime(2026, 12, 25, 9, 0), str(due))
    try:
        memory.next_scheduled_due("25:99", "daily")
        bad_time = False
    except ValueError:
        bad_time = True
    check("scheduled task refuses a bad time", bad_time)

    folder = tempfile.mkdtemp(prefix="clicker_schedule_")
    store = memory.MemoryStore(os.path.join(folder, "memory.json"))

    class Stub:
        def __init__(self):
            self.cfg = {}
            self.busy = False
            self.store = store
            self.started = []

        def post(self, fn):
            fn()

        def start_routine(self, entry):
            self.started.append(entry.get("id"))

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sport = sock.getsockname()[1]
    sock.close()
    stub = Stub()
    ph = phone_mod.PhoneServer(stub, port=sport, code="TEST1", bind="127.0.0.1", https_port=0)
    ph.start()
    try:
        base = "http://127.0.0.1:%d" % sport
        page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
        check("phone page has a Schedule tasks button", 'id="scheduleBtn"' in page and "/schedule?code=" in page)
        sched_page = urllib.request.urlopen(base + "/schedule?code=TEST1", timeout=5).read().decode("utf-8", "replace")
        check("schedule page has the daily task form", all(s in sched_page for s in (
            'id="taskTime"', 'id="taskPrompt"', 'id="taskRepeat"', 'value="daily"',
            'Save scheduled task', 'Run now', 'Delete', 'Every day')))

        def post(path, payload):
            req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                return urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
            except urllib.error.HTTPError as exc:
                return exc.read().decode("utf-8")

        added = json.loads(post("/api/tasks/add", {
            "code": "TEST1", "title": "Morning plan", "time": "09:00", "repeat": "daily",
            "prompt": "Check my schedule and reminders, then give me a short plan for today."}))
        task = added.get("task", {})
        saved = store.get_reminder(task.get("id", ""))
        check("phone saves a daily task for Clicker to do", added.get("ok") and saved
              and saved.get("kind") == "routine" and saved.get("repeat") == "daily"
              and saved.get("due", "")[11:16] == "09:00"
              and "short plan" in saved.get("prompt", "") and saved.get("due", "").startswith("20"), str(added))
        tasks = json.loads(urllib.request.urlopen(base + "/api/tasks?code=TEST1", timeout=5).read().decode("utf-8"))
        check("phone lists the scheduled task", tasks.get("ok") and any(
            t.get("text") == "Morning plan" and t.get("repeat") == "daily" for t in tasks.get("tasks", [])), str(tasks))
        sched_page = urllib.request.urlopen(base + "/schedule?code=TEST1", timeout=5).read().decode("utf-8", "replace")
        check("schedule page shows the saved task", "Morning plan" in sched_page and "next:" in sched_page)
        ran = json.loads(post("/api/tasks/run", {"code": "TEST1", "id": saved["id"]}))
        check("phone can run a scheduled task now", ran.get("ok") and stub.started == [saved["id"]], str(ran))
        deleted = json.loads(post("/api/tasks/delete", {"code": "TEST1", "id": saved["id"]}))
        check("phone can delete a scheduled task", deleted.get("ok") and store.get_reminder(saved["id"]) is None)
        bad = json.loads(post("/api/tasks/add", {"code": "NOPE", "prompt": "x", "time": "09:00"}))
        check("scheduling from the phone needs the code", not bad.get("ok"), str(bad))
        bad_time = json.loads(post("/api/tasks/add", {"code": "TEST1", "prompt": "x", "time": "25:99"}))
        check("phone schedule rejects a bad time", not bad_time.get("ok") and "time" in bad_time.get("error", "").lower(), str(bad_time))
    finally:
        ph.stop()

    panel_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clicker", "panel.py"), encoding="utf-8").read()
    check("PC panel has a New task form and Run now", all(s in panel_src for s in (
        "New task", "Run now", "new_reminder", "next_scheduled_due", "Save task")))
    check("prompt explains daily scheduling on the phone and PC", "Schedule tasks" in prompt.SYSTEM_PROMPT
          and "New task" in prompt.SYSTEM_PROMPT and "repeat daily" in prompt.SYSTEM_PROMPT)


def test_stability_fixes():
    import inspect
    from types import SimpleNamespace
    from clicker import app as app_mod, memory, tutorial

    first_ok = app_mod._single_instance_guard("Local\\ClickerSelfCheck_%d" % os.getpid(), notify=False)
    second_ok = app_mod._single_instance_guard("Local\\ClickerSelfCheck_%d" % os.getpid(), notify=False)
    check("only one copy of Clicker can run", first_ok is True and second_ok is False)
    try:
        if os.name == "nt" and app_mod._INSTANCE_HANDLE:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(app_mod._INSTANCE_HANDLE))
    except Exception:
        pass
    app_mod._INSTANCE_HANDLE = None

    folder = tempfile.mkdtemp(prefix="clicker_stable_")
    store = memory.MemoryStore(os.path.join(folder, "memory.json"))
    fake = SimpleNamespace(store=store, tutorial_step="name")
    store.set_profile(name="", plans="", tutorial_done=False)
    app_mod.ClickerApp._skip_tutorial(fake)
    check("closing the welcome chat skips it for next start", fake.tutorial_step is None
          and store.profile().get("tutorial_done") is True and not tutorial.tutorial_pending(store))
    app_src = inspect.getsource(app_mod)
    check("close_all skips the welcome chat", "self._skip_tutorial()" in inspect.getsource(app_mod.ClickerApp.close_all))
    check("welcome chat says how to skip", "Press Esc to skip" in inspect.getsource(app_mod.ClickerApp._ask_tutorial))
    main_src = inspect.getsource(app_mod.main)
    check("startup is guarded and logs crashes", "_single_instance_guard()" in main_src
          and "_write_crash_log()" in main_src and "crash.log" in app_src)
    readme = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md"), encoding="utf-8").read()
    check("README explains stable start and crash log", "Stable start" in readme and "crash.log" in readme)


def test_bluetooth_audio():
    from clicker import bt_audio, prompt, tools

    check("bluetooth filter path helper builds an openable path",
          bt_audio.filter_path("##?#BTHENUM#Dev#x#{G}", "\\src") == "\\\\?\\BTHENUM#Dev#x#{G}\\src")
    check("bluetooth path helper reads the MAC address",
          bt_audio.mac_from_path("BTHENUM#x#7&10d434ce&0&70DB0595AE56_C00000000#{G}") == "70DB0595AE56")
    check("bluetooth name helper shortens hands-free names",
          bt_audio.base_name("V60044BT Hands-Free") == "V60044BT" and bt_audio.base_name("JBL Stereo") == "JBL")
    devices = bt_audio.list_headphones()
    check("bluetooth lists paired headphones safely", isinstance(devices, list)
          and "Bluetooth" in bt_audio.describe_headphones(devices))
    check("bluetooth rejects a missing filter path cleanly", bt_audio.ks_oneshot("\\\\?\\nope\\src", True) is False)

    orig_list = bt_audio.list_headphones
    orig_conn = bt_audio.connect_headphone
    orig_disc = bt_audio.disconnect_headphone
    orig_settings = bt_audio.open_bluetooth_settings
    try:
        fake = [{"name": "Test Buds", "mac": "AA:BB:CC:DD:EE:FF", "connected": False,
                 "paired": True, "filters": ["p"], "profiles": ["stereo"]}]
        bt_audio.list_headphones = lambda: fake
        bt_audio.connect_headphone = lambda query="", wait=6.0: (True, "%s is connected now." % (query or "Test Buds"))
        bt_audio.disconnect_headphone = lambda query="", wait=5.0: (True, "%s is disconnected." % (query or "Test Buds"))
        bt_audio.open_bluetooth_settings = lambda: (True, "Opened Bluetooth settings.")
        cfg = {"allow_control": True}
        out = tools.execute_tool("bluetooth_audio", {"action": "list"}, cfg, None)
        check("bluetooth list tool shows paired headphones", "Test Buds" in out, out)
        out = tools.execute_tool("bluetooth_audio", {"action": "connect", "name": "Test Buds"}, cfg, None)
        check("bluetooth connect tool connects by name", "Test Buds is connected now" in out, out)
        out = tools.execute_tool("bluetooth_audio", {"action": "disconnect", "name": "Test Buds"}, cfg, None)
        check("bluetooth disconnect tool disconnects by name", "Test Buds is disconnected" in out, out)
        out = tools.execute_tool("bluetooth_audio", {"action": "settings"}, cfg, None)
        check("bluetooth settings tool opens pairing settings", "Opened Bluetooth settings" in out, out)
        off = tools.execute_tool("bluetooth_audio", {"action": "list"}, {"allow_control": False}, None)
        check("bluetooth tool respects the PC control switch", "PC control is turned off" in off, off)
    finally:
        bt_audio.list_headphones = orig_list
        bt_audio.connect_headphone = orig_conn
        bt_audio.disconnect_headphone = orig_disc
        bt_audio.open_bluetooth_settings = orig_settings
    schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "bluetooth_audio"), {})
    desc = schema.get("function", {}).get("description", "")
    check("bluetooth tool and prompt explain headphones and limits", all(word in desc for word in (
        "Bluetooth", "paired", "connect", "disconnect", "default"))
          and "36. Bluetooth headphones" in prompt.SYSTEM_PROMPT
          and "already paired with Windows" in prompt.SYSTEM_PROMPT
          and "not connected yet" in prompt.SYSTEM_PROMPT)
    readme = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md"), encoding="utf-8").read()
    check("README explains Bluetooth headphones", "Bluetooth headphones" in readme
          and "Bluetooth & devices" in readme and "default sound device" in readme)


def test_bluetooth_repair():
    from clicker import bt_audio, prompt, tools

    saved = (bt_audio.bluetooth_services, bt_audio.start_bluetooth_service, bt_audio.radio_status,
             bt_audio.set_bluetooth_radio, bt_audio.toggle_bluetooth_radio, bt_audio.pnp_bluetooth_devices,
             bt_audio.is_admin, bt_audio.restart_bluetooth_adapter, bt_audio.restart_pnp_device,
             bt_audio.list_headphones, bt_audio.paired_devices, bt_audio.connect_headphone,
             bt_audio.forget_bluetooth_device, bt_audio.open_bluetooth_settings,
             bt_audio.diagnose_bluetooth, bt_audio.repair_bluetooth)
    try:
        bt_audio.bluetooth_services = lambda: [
            {"name": "bthserv", "status": "Running", "start_type": "Manual"},
            {"name": "BluetoothUserService_1", "status": "Running", "start_type": "Manual"},
        ]
        bt_audio.radio_status = lambda: {"available": True, "state": "on", "name": "Bluetooth", "error": ""}
        bt_audio.pnp_bluetooth_devices = lambda: [
            {"name": "Qualcomm Bluetooth", "status": "OK", "instance_id": "USB\\BT", "problem": 0, "present": True},
            {"name": "Broken Buds", "status": "Error", "instance_id": "BTH\\BROKEN", "problem": 43, "present": True},
        ]
        bt_audio.paired_devices = lambda: [{"name": "Test Buds", "mac": "AA:BB:CC:DD:EE:FF", "connected": False,
                                            "remembered": True, "audio": True}]
        bt_audio.list_headphones = lambda: [{"name": "Test Buds", "mac": "AA:BB:CC:DD:EE:FF", "connected": False,
                                             "paired": True, "filters": ["p"], "profiles": ["stereo"]}]
        diag = tools.execute_tool("bluetooth_audio", {"action": "diagnose"}, {"allow_control": True}, None)
        check("bluetooth diagnose shows radio, services, device errors and paired devices",
              all(s in diag for s in ("Bluetooth radio: on", "Service bthserv: Running", "Qualcomm Bluetooth",
                                      "Broken Buds", "problem code 43", "Test Buds", "not connected")), diag[:260])

        calls = []
        bt_audio.bluetooth_services = lambda: [{"name": "bthserv", "status": "Stopped", "start_type": "Manual"}]
        bt_audio.start_bluetooth_service = lambda name: (calls.append(("service", name)) or
                                                          (True, "Started service %s." % name))
        def fake_set_radio(on):
            calls.append(("radio", on))
            return True, "Bluetooth is %s now." % ("on" if on else "off")
        bt_audio.set_bluetooth_radio = fake_set_radio
        bt_audio.is_admin = lambda: False
        bt_audio.connect_headphone = lambda query="", wait=6.0: (calls.append(("connect", query)) or
                                                                 (True, "%s is connected now." % (query or "Test Buds")))
        bt_audio.pnp_bluetooth_devices = lambda: [
            {"name": "Qualcomm Bluetooth", "status": "OK", "instance_id": "USB\\BT", "problem": 0, "present": True}]
        out = tools.execute_tool("bluetooth_audio", {"action": "repair"}, {"allow_control": True}, None)
        check("bluetooth repair starts services, restarts radio and reconnects the only headset",
              "Started service bthserv" in out and "Restarted the Bluetooth radio" in out
              and "Test Buds is connected now" in out and "Bluetooth looks OK now" in out
              and ("service", "bthserv") in calls and ("radio", False) in calls and ("radio", True) in calls
              and ("connect", "Test Buds") in calls, str((out, calls))[:300])

        bt_audio.bluetooth_services = lambda: [{"name": "bthserv", "status": "Running", "start_type": "Manual"}]
        bt_audio.radio_status = lambda: {"available": True, "state": "off", "name": "Bluetooth", "error": ""}
        radio_calls = []
        bt_audio.set_bluetooth_radio = lambda on: (radio_calls.append(on) or (True, "Bluetooth is on now."))
        bt_audio.pnp_bluetooth_devices = lambda: [{"name": "Qualcomm Bluetooth", "status": "Error",
                                                   "instance_id": "USB\\BT", "problem": 43, "present": True}]
        fail_out = bt_audio.repair_bluetooth("Test Buds")
        check("bluetooth repair reports admin and pairing limits honestly",
              "turned" not in fail_out.lower().split("still needs you")[0]
              and "Still needs you" in fail_out and "needs administrator rights" in fail_out
              and "Bluetooth looks OK now" not in fail_out and radio_calls == [True], fail_out[:260])

        bt_audio.forget_bluetooth_device = lambda query: (True, "Forgot %s." % query)
        bt_audio.open_bluetooth_settings = lambda: (True, "Opened Bluetooth settings. Add device and approve the PIN.")
        toggle_calls = []
        bt_audio.set_bluetooth_radio = lambda on: (toggle_calls.append(on) or (True, "Bluetooth is %s now." % ("on" if on else "off")))
        bt_audio.toggle_bluetooth_radio = lambda: (toggle_calls.append("toggle") or (True, "Toggled Bluetooth."))
        f = tools.execute_tool("bluetooth_audio", {"action": "forget", "name": "Test Buds"}, {"allow_control": True}, None)
        s = tools.execute_tool("bluetooth_audio", {"action": "settings"}, {"allow_control": True}, None)
        r1 = tools.execute_tool("bluetooth_audio", {"action": "radio", "state": "off"}, {"allow_control": True}, None)
        r2 = tools.execute_tool("bluetooth_audio", {"action": "radio", "state": "on"}, {"allow_control": True}, None)
        r3 = tools.execute_tool("bluetooth_audio", {"action": "radio", "state": "toggle"}, {"allow_control": True}, None)
        check("bluetooth tool exposes forget, settings and radio control",
              "Forgot Test Buds" in f and "Opened Bluetooth settings" in s and "Add device" in s
              and "Bluetooth is off now" in r1 and "Bluetooth is on now" in r2 and "Toggled Bluetooth" in r3
              and toggle_calls == [False, True, "toggle"], str((f, s, r1, r2, r3, toggle_calls))[:260])
    finally:
        (bt_audio.bluetooth_services, bt_audio.start_bluetooth_service, bt_audio.radio_status,
         bt_audio.set_bluetooth_radio, bt_audio.toggle_bluetooth_radio, bt_audio.pnp_bluetooth_devices,
         bt_audio.is_admin, bt_audio.restart_bluetooth_adapter, bt_audio.restart_pnp_device,
         bt_audio.list_headphones, bt_audio.paired_devices, bt_audio.connect_headphone,
         bt_audio.forget_bluetooth_device, bt_audio.open_bluetooth_settings,
         bt_audio.diagnose_bluetooth, bt_audio.repair_bluetooth) = saved
    check("bluetooth forget helper checks the device name",
          bt_audio.forget_bluetooth_device("")[0] is False and "Tell me the Bluetooth device name" in bt_audio.forget_bluetooth_device("")[1])
    schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "bluetooth_audio"), {})
    desc = schema.get("function", {}).get("description", "")
    enum = schema.get("function", {}).get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    check("bluetooth tool and prompt explain diagnose, repair, radio and PIN limits",
          all(a in enum for a in ("diagnose", "repair", "radio", "forget", "settings"))
          and all(word in desc for word in ("diagnose", "repair", "radio", "forget", "PIN"))
          and "action diagnose" in prompt.SYSTEM_PROMPT and "action repair" in prompt.SYSTEM_PROMPT
          and "action forget" in prompt.SYSTEM_PROMPT and "cannot silently pair" in prompt.SYSTEM_PROMPT)
    readme = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md"), encoding="utf-8").read()
    check("README explains Bluetooth check, repair and radio control",
          "Bluetooth check, repair and radio control" in readme and "forget my <name> Bluetooth device" in readme
          and "administrator rights" in readme)


def test_game_remake():
    import shutil
    from clicker import gamekit

    folder = tempfile.mkdtemp(prefix="clicker_remake_")
    try:
        root = os.path.join(folder, "ClickerGames")
        source = os.path.join(root, "rocket-quest")
        gamekit.create_game("platformer", source, title="Rocket Quest", accent="#22c55e")
        with open(os.path.join(source, "hero.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"test-art")
        source_levels = gamekit.read_levels_file(source)
        info = gamekit.remake_game_from_library("rocket", title="Star Hopper",
                                                idea="space version with faster jumps", root=root)
        target = os.path.join(root, "star-hopper")
        new_levels = gamekit.read_levels_file(target)
        page = open(os.path.join(target, "index.html"), encoding="utf-8").read()
        note = open(os.path.join(target, "remix.txt"), encoding="utf-8").read()
        check("remake builds a fresh own game with new levels and copied art", info["name"] == "star-hopper"
              and info["title"] == "Star Hopper" and info["source"] == "Rocket Quest"
              and info["kind"] == "platformer" and len(new_levels) == len(source_levels) + 2
              and os.path.isfile(os.path.join(target, "hero.png")) and "Star Hopper" in page
              and "Rocket Quest" in note and "space version with faster jumps" in note
              and "my own new version" in note, str(info))
        second = gamekit.remake_game_from_library("Rocket Quest", title="Star Hopper", root=root)
        check("second remake gets its own new folder", second["name"] == "star-hopper-2"
              and os.path.isfile(os.path.join(root, "star-hopper-2", "index.html")), second["name"])
        try:
            gamekit.find_game("no such game", root)
            missing = ""
        except ValueError as exc:
            missing = str(exc)
        check("remake explains a missing game and lists saved games", "could not find" in missing
              and "Rocket Quest" in missing, missing)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_projects_and_more():
    import shutil
    import subprocess
    import sys as _sys
    from clicker import automation, projectkit, prompt, tools

    folder = tempfile.mkdtemp(prefix="clicker_projects_")
    try:
        root = os.path.join(folder, "ClickerProjects")
        check("projectkit guesses AI, web, python and docs kinds",
              projectkit.detect_kind("an AI chatbot that helps me study") == "ai"
              and projectkit.detect_kind("a portfolio website for my art") == "web"
              and projectkit.detect_kind("a python script that sorts my downloads") == "python"
              and projectkit.detect_kind("a game about a space cat") == "game"
              and projectkit.detect_kind("anything at all with no words") == "python")
        ai = projectkit.create_project("an AI chatbot that helps me study", root=root, title="Study Buddy")
        ai_folder = sys_path = ai["folder"]
        ai_files = ["README.md", "PLAN.md", "TASKS.md", "AGENTS.md", "app.py", "prompts.py",
                    "config.example.json", ".env.example", "requirements.txt", "tests/test_app.py"]
        check("create_project makes an AI project with plan and helper files", ai["kind"] == "ai"
              and ai["title"] == "Study Buddy" and ai["name"] == "study-buddy"
              and all(os.path.isfile(os.path.join(ai_folder, name)) for name in ai_files)
              and os.path.isdir(os.path.join(ai_folder, "data")) and os.path.isdir(os.path.join(ai_folder, "docs")),
              str(ai))
        ai_readme = open(os.path.join(ai_folder, "README.md"), encoding="utf-8").read()
        ai_config = json.load(open(os.path.join(ai_folder, "config.example.json"), encoding="utf-8"))
        ai_app = open(os.path.join(ai_folder, "app.py"), encoding="utf-8").read()
        check("AI project uses safe example settings and a real local model starter",
              "Study Buddy" in ai_readme and ai_config.get("provider") == "ollama"
              and "base_url" in ai_config and "api/generate" in ai_app and "def ask_ai" in ai_app
              and "def load_config" in ai_app and "OPENAI_API_KEY=" in open(os.path.join(ai_folder, ".env.example"), encoding="utf-8").read()
              and "sk-" not in ai_app)
        ai_test = subprocess.run([_sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                 cwd=ai_folder, capture_output=True, text=True, timeout=30)
        check("AI project starter tests pass without a model", ai_test.returncode == 0,
              (ai_test.stdout + ai_test.stderr)[-500:])
        py = projectkit.create_project("a python script that sorts my downloads", root=root, title="Download Sorter")
        py_test = subprocess.run([_sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                 cwd=py["folder"], capture_output=True, text=True, timeout=30)
        run_py = subprocess.run([_sys.executable, "main.py", "Ada"], cwd=py["folder"],
                                capture_output=True, text=True, timeout=20)
        check("python project has working starter and passing tests", py["kind"] == "python"
              and py_test.returncode == 0 and "Hello, Ada" in run_py.stdout,
              (py_test.stdout + py_test.stderr + run_py.stdout + run_py.stderr)[-400:])
        web = projectkit.create_project("a portfolio website for my art", root=root, title="Art Portfolio")
        web_html = open(os.path.join(web["folder"], "index.html"), encoding="utf-8").read()
        check("web project has index, style, script and folders", web["kind"] == "web"
              and "Art Portfolio" in web_html and os.path.isfile(os.path.join(web["folder"], "style.css"))
              and os.path.isfile(os.path.join(web["folder"], "app.js"))
              and os.path.isdir(os.path.join(web["folder"], "assets")), str(web))
        node = projectkit.create_project("a node express app for notes", root=root, title="Note Server")
        node_json = json.load(open(os.path.join(node["folder"], "package.json"), encoding="utf-8"))
        check("node project has valid package.json and starter files", node["kind"] == "node"
              and node_json.get("name") == "note-server" and node_json.get("scripts", {}).get("test") == "node test.js"
              and os.path.isfile(os.path.join(node["folder"], "index.js")), str(node))
        check("project folder names stay unique", projectkit.create_project("another AI helper", root=root, title="Study Buddy")["name"] == "study-buddy-2")
        try:
            projectkit.create_project("anything", folder=ai_folder, title="Again")
            busy = ""
        except ValueError as exc:
            busy = str(exc)
        check("create_project asks for a new folder when one is full", "already has files" in busy, busy)
        out = tools.execute_tool("create_project", {"idea": "a python notes tool", "title": "Quick Notes", "folder": os.path.join(folder, "tool-notes")},
                                 {"allow_files": True}, None)
        check("create_project tool builds a project and explains next steps", "Quick Notes" in out
              and "PLAN.md" in out and "Run it:" in out
              and os.path.isfile(os.path.join(folder, "tool-notes", "main.py")), out)
        out_off = tools.execute_tool("create_project", {"idea": "x"}, {"allow_files": False}, None)
        check("create_project tool respects the file access switch", "File access is turned off" in out_off, out_off)
        renamed = tools.execute_tool("rename_file", {"path": os.path.join(folder, "tool-notes", "main.py"), "new_name": "start.py"},
                                     {"allow_files": True}, None)
        check("rename_file renames a file safely", "Renamed" in renamed
              and os.path.isfile(os.path.join(folder, "tool-notes", "start.py"))
              and not os.path.exists(os.path.join(folder, "tool-notes", "main.py")), renamed)
        bad_rename = tools.execute_tool("rename_file", {"path": os.path.join(folder, "tool-notes", "start.py"), "new_name": "../evil.py"},
                                        {"allow_files": True}, None)
        check("rename_file refuses path separators", "no folder path" in bad_rename
              and os.path.isfile(os.path.join(folder, "tool-notes", "start.py")), bad_rename)
        drag_calls = []
        orig_drag = tools.automation.drag
        tools.automation.drag = lambda *a, **k: drag_calls.append((a, k))
        try:
            dout = tools.execute_tool("drag_mouse", {"from_x": 100, "from_y": 200, "to_x": 800, "to_y": 600, "duration": 0.4},
                                      {"allow_control": True}, None)
            check("drag_mouse tool drags from one point to another", "Dragged from" in dout and len(drag_calls) == 1
                  and len(drag_calls[0][0]) == 6 and drag_calls[0][0][2] > drag_calls[0][0][0], str(drag_calls))
        finally:
            tools.automation.drag = orig_drag
        doff = tools.execute_tool("drag_mouse", {"from_x": 1, "from_y": 1, "to_x": 2, "to_y": 2}, {"allow_control": False}, None)
        check("drag_mouse respects the PC control switch", "PC control is turned off" in doff, doff)
        sent_flags = []
        orig_send, orig_move, orig_sleep = automation._send, automation.move_to, automation.time.sleep
        automation._send = lambda inputs: sent_flags.extend(i.union.mi.dwFlags for i in inputs)
        automation.move_to = lambda x, y: None
        automation.time.sleep = lambda s: None
        try:
            automation.drag(10, 20, 300, 400, duration=0.2)
        finally:
            automation._send, automation.move_to, automation.time.sleep = orig_send, orig_move, orig_sleep
        check("automation drag presses, moves and releases the mouse",
              bool(sent_flags) and any(f & automation._MOUSEEVENTF_LEFTDOWN for f in sent_flags)
              and any(f & automation._MOUSEEVENTF_LEFTUP for f in sent_flags), str(sent_flags))
        readme = open("README.md", encoding="utf-8").read()
        names = [t["function"]["name"] for t in tools.tool_schemas()]
        check("project, folder and drag tools are offered and explained",
              all(n in names for n in ("create_project", "rename_file", "drag_mouse"))
              and "38. Projects, folders and doing the work" in prompt.SYSTEM_PROMPT
              and "drag_mouse" in prompt.SYSTEM_PROMPT and "PLAN.md" in prompt.SYSTEM_PROMPT
              and "Project folders from any idea" in readme and "Mouse drag and drop" in readme)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_free_colors_voices():
    import shutil
    import urllib.error
    from clicker import ai, config as config_mod, personas, phone as phone_mod, theme

    check("many colors plus custom hex", len(theme.PALETTES) >= 30 and theme.key_for({"accent": "#FF8800"}) == "#ff8800"
          and theme.palette("#ff8800")["core"] == "#ff8800" and theme.palette("#ff8800")["dark"] != "#ff8800"
          and theme.normalize_key("not a color") == "" and "#ff8800" in theme.choices({"accent": "#ff8800"})
          and theme.palette_label({"accent": "#ff8800"}) == "Custom color #ff8800")

    cfg = config_mod.default_config()
    check("free provider and extras listed", config_mod.PROVIDERS["free"]["label"].startswith("Clicker Free")
          and config_mod.PROVIDERS["free"]["needs_key"] is False
          and "pollinations" in config_mod.PROVIDERS["free"]["base_url"])
    fb_info = config_mod.PROVIDERS["freebuff"]
    oa_info = config_mod.PROVIDERS["openai"]
    any_info = config_mod.PROVIDERS["custom"]
    check("Freebuff, ChatGPT, Claude, DeepSeek, Gemini and Any AI providers are listed",
          fb_info["base_url"] == "https://api.freebuff.page/v1"
          and fb_info["model"] == "deepseek/deepseek-v4-flash-fast"
          and fb_info["needs_key"] is True and fb_info.get("plain_chat") is True
          and fb_info["key_url"] == "https://freebuff.com/account/api"
          and oa_info["base_url"] == "https://api.openai.com/v1" and oa_info["model"] == "gpt-4.1-mini"
          and oa_info["needs_key"] is True and "ChatGPT" in oa_info["label"]
          and config_mod.PROVIDERS["gemini"]["base_url"].startswith("https://generativelanguage.googleapis.com")
          and any_info["needs_key"] is False and "Any AI" in any_info["label"]
          and "OpenAI-compatible" in any_info["label"], str((fb_info, oa_info, any_info)))
    cl_info = config_mod.PROVIDERS["anthropic"]
    ds_info = config_mod.PROVIDERS["deepseek"]
    check("Claude and DeepSeek presets are OpenAI-compatible",
          cl_info["base_url"] == "https://api.anthropic.com/v1/" and cl_info["model"] == "claude-sonnet-5-5"
          and cl_info["needs_key"] is True and "Claude" in cl_info["label"] and "Anthropic" in cl_info["label"]
          and cl_info["key_url"] == "https://platform.claude.com/settings/keys"
          and ds_info["base_url"] == "https://api.deepseek.com/v1" and ds_info["model"] == "deepseek-flash"
          and ds_info["needs_key"] is True and "DeepSeek" in ds_info["label"]
          and ds_info["key_url"] == "https://platform.deepseek.com/api_keys"
          and ai.chat_url(cl_info["base_url"]) == "https://api.anthropic.com/v1/chat/completions"
          and ai.chat_url(ds_info["base_url"]) == "https://api.deepseek.com/v1/chat/completions"
          and config_mod.PROVIDERS["custom"]["label"] == "Any AI (OpenAI-compatible API)",
          str((cl_info, ds_info)))
    key, label = personas.add_custom_voice(cfg, "Deep Jarvis", "ryan", 0.9, -5)
    check("custom voice is created and saved in config", key == "custom-deep-jarvis" and "Deep Jarvis" in label
          and any(v["id"] == key for v in personas.custom_voices(cfg))
          and personas.edge_voice_for(cfg, key) == "en-GB-RyanNeural"
          and personas.voice_settings(cfg, key) == ("en-GB-RyanNeural", 0.9, -5)
          and label in personas.voice_choices(cfg).values())
    bad_voice = False
    try:
        personas.add_custom_voice(cfg, "", "auto", 1, 0)
    except ValueError:
        bad_voice = True
    check("custom voice checks the name", bad_voice and "device" in personas.voice_choices(cfg, include_device=True))
    check("many built-in neural voices", len(personas.EDGE_VOICE_CHOICES) >= 35
          and all(k in personas.EDGE_VOICE_CHOICES for k in ("denise", "katja", "xiaoxiao", "ryan", "auto")))

    sent = []
    def fake_post(url, payload, headers, timeout=60):
        sent.append(payload)
        if "tools" in payload:
            raise ai.AIError("The AI service returned error 400: bad request")
        if len(sent) == 1:
            raise ai.AIError('The AI service returned error 413: PAYLOAD_TOO_LARGE')
        return {"choices": [{"message": {"role": "assistant", "content": "Free answer"}}]}
    orig_post = ai._post
    ai._post = fake_post
    try:
        msgs = [{"role": "system", "content": "x" * 9000}, {"role": "user", "content": [
            {"type": "text", "text": "What is on my screen?"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}}]}]
        answer = ai.chat(msgs, cfg, tools=[{"type": "function", "function": {"name": "x", "parameters": {}}}])
        first = sent[0]
        retry = sent[-1]
        check("free chat uses the Pollinations endpoint directly", ai.chat_url("https://text.pollinations.ai/openai") == "https://text.pollinations.ai/openai")
        check("free chat shortens prompt, drops pictures and tools, and retries on 413",
              answer.get("content") == "Free answer"
              and "tools" not in first and isinstance(first["messages"][1]["content"], str)
              and "What is on my screen?" in first["messages"][1]["content"]
              and "You are Clicker" in first["messages"][0]["content"]
              and len(first["messages"][0]["content"]) < 300
              and len(retry["messages"][0]["content"]) < 200 and "tools" not in retry)
    finally:
        ai._post = orig_post

    fallback_urls = []
    def fake_post_free_backup(url, payload, headers, timeout=120):
        fallback_urls.append(url)
        if "pollinations" in url:
            raise ai.AIError("Clicker Free is taking a short pause: the free online service allows one reply every 45 seconds on this network.")
        if "kilo" in url:
            raise ai.AIError("The AI service returned error 429: busy")
        return {"choices": [{"message": {"role": "assistant", "content": "Backup free answer"}}]}
    ai._post = fake_post_free_backup
    try:
        free_cfg = config_mod.default_config()
        fb_ans = ai.chat([{"role": "user", "content": "hi"}], free_cfg)
        check("free chat falls back to other no-key services",
              fb_ans.get("content") == "Backup free answer"
              and any("pollinations" in u for u in fallback_urls)
              and any("kilo" in u for u in fallback_urls)
              and any("ovh" in u for u in fallback_urls), str(fallback_urls))
    finally:
        ai._post = orig_post

    fb_sent = []
    def fake_post_fb(url, payload, headers, timeout=120):
        fb_sent.append((url, payload, headers))
        return {"choices": [{"message": {"role": "assistant", "content": "Freebuff answer"}}]}
    fb_cfg = config_mod.default_config("freebuff")
    fb_cfg["api_key"] = "fb-free-test"
    ai._post = fake_post_fb
    try:
        fb_msgs = [{"role": "system", "content": "x" * 9000}, {"role": "user", "content": [
            {"type": "text", "text": "Hello Freebuff"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}}]}]
        fb_ans = ai.chat(fb_msgs, fb_cfg, tools=[{"type": "function", "function": {"name": "x", "parameters": {}}}])
        fb_url, fb_payload, fb_headers = fb_sent[0]
        check("Freebuff chat uses its endpoint, key and plain chat",
              fb_ans.get("content") == "Freebuff answer"
              and fb_url == "https://api.freebuff.page/v1/chat/completions"
              and fb_headers.get("Authorization") == "Bearer fb-free-test"
              and fb_payload.get("model") == "deepseek/deepseek-v4-flash-fast"
              and "tools" not in fb_payload
              and isinstance(fb_payload["messages"][1]["content"], str)
              and "Hello Freebuff" in fb_payload["messages"][1]["content"]
              and "You are Clicker" in fb_payload["messages"][0]["content"]
              and len(fb_payload["messages"][0]["content"]) < 300,
              str((fb_url, fb_payload, fb_headers))[:400])
    finally:
        ai._post = orig_post

    oa_sent = []
    def fake_post_oa(url, payload, headers, timeout=120):
        oa_sent.append((url, dict(payload)))
        if "max_tokens" in payload:
            raise ai.AIError("The AI service returned error 400: Unsupported parameter max_tokens")
        return {"choices": [{"message": {"role": "assistant", "content": "OpenAI answer"}}]}
    oa_cfg = config_mod.default_config("openai")
    oa_cfg["api_key"] = "sk-test"
    ai._post = fake_post_oa
    try:
        oa_ans = ai.chat([{"role": "user", "content": "hi"}], oa_cfg,
                         tools=[{"type": "function", "function": {"name": "x", "parameters": {}}}])
        check("ChatGPT chat keeps tools and retries with max_completion_tokens",
              oa_ans.get("content") == "OpenAI answer"
              and oa_sent[0][0] == "https://api.openai.com/v1/chat/completions"
              and "tools" in oa_sent[0][1] and "max_tokens" in oa_sent[0][1]
              and "tools" in oa_sent[-1][1] and "max_completion_tokens" in oa_sent[-1][1]
              and "max_tokens" not in oa_sent[-1][1], str(oa_sent)[:400])
    finally:
        ai._post = orig_post
    check("rate limit errors name the provider",
          "Freebuff" in ai._friendly_error(429, "", "https://api.freebuff.page/v1/chat/completions")
          and "OpenAI" in ai._friendly_error(429, "", "https://api.openai.com/v1/chat/completions")
          and "quota" in ai._friendly_error(429, "", "https://api.openai.com/v1/chat/completions")
          and "free online service" in ai._friendly_error(429, "", "https://text.pollinations.ai/openai"))

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    pport = sock.getsockname()[1]
    sock.close()

    class VoiceStub:
        def __init__(self):
            self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker", "custom_voices": []}
            self.busy = False

        def remote_ask(self, text, speaker=None):
            return "Reply: " + text

    folder = tempfile.mkdtemp(prefix="clicker_voice_api_")
    old_cfg = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
    stub = VoiceStub()
    ph = phone_mod.PhoneServer(stub, port=pport, code="VOICE1", bind="127.0.0.1", https_port=0)

    def post_json(path, payload, code="VOICE1"):
        data = dict(payload)
        data["code"] = code
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (pport, path), data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(req, timeout=8)

    ph.start()
    orig_synth = phone_mod.synth_voice
    try:
        base = "http://127.0.0.1:%d" % pport
        page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
        check("phone page has Jarvis talk button, Voice Studio and Colors",
              'id="jarvisBtn"' in page and 'id="voiceBtn"' in page and 'id="colorBtn"' in page
              and "Voice Studio" in page and "Create your own voice" in page and "/api/tts" in page
              and 'data-accent="rainbow"' in page and "__THEME_OPTIONS__" not in page
              and "__PERSONA_NAME__" not in page, page[:80])
        voices = json.loads(urllib.request.urlopen(base + "/api/voices?code=VOICE1", timeout=5).read().decode())
        vmap = {v["key"]: v["label"] for v in voices.get("voices", [])}
        check("phone voice list has all voices and device voice", voices.get("ok") and "auto" in vmap and "ryan" in vmap
              and "device" in vmap and len(voices.get("builtin", [])) >= 35 and voices.get("persona") == "Jarvis", str(voices)[:120])
        created = json.loads(post_json("/api/voices/save", {"name": "My Calm Voice", "base": "ryan", "rate": 0.85, "pitch": -3}).read().decode())
        check("phone creates a custom voice", created.get("ok") and created.get("key") == "custom-my-calm-voice"
              and stub.cfg["custom_voices"][0]["name"] == "My Calm Voice", str(created))
        picked = json.loads(post_json("/api/voices/select", {"voice": created["key"]}).read().decode())
        check("phone selects custom voice", picked.get("ok") and stub.cfg["voice"] == created["key"])
        bad_http = False
        try:
            post_json("/api/voices/select", {"voice": "nope"})
        except urllib.error.HTTPError as exc:
            bad_http = exc.code == 400
        check("phone refuses unknown voice", bad_http)
        colored = json.loads(post_json("/api/theme", {"accent": "#FF8800"}).read().decode())
        check("phone changes app color to custom hex", colored.get("ok") and stub.cfg["accent"] == "#ff8800"
              and colored.get("palette", {}).get("core") == "#ff8800")
        saved_cfg = json.load(open(os.environ["CLICKER_CONFIG"], encoding="utf-8"))
        check("phone color and voice are saved to config file", saved_cfg.get("accent") == "#ff8800"
              and saved_cfg.get("voice") == created["key"])
        page2 = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
        check("phone page uses the custom color", "#ff8800" in page2 and "rgba(255,136,0," in page2)
        phone_mod.synth_voice = lambda text, key, c: b"ID3FAKE-MP3-DATA"
        req = urllib.request.Request(base + "/api/tts", data=json.dumps({"code": "VOICE1", "text": "Hello", "voice": "auto"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        resp = urllib.request.urlopen(req, timeout=8)
        audio = resp.read()
        check("phone TTS returns MP3 audio", resp.headers.get("Content-Type", "").startswith("audio/mpeg")
              and audio == b"ID3FAKE-MP3-DATA", str(audio[:20]))
        status = json.loads(urllib.request.urlopen(base + "/api/status?code=VOICE1", timeout=5).read().decode())
        check("phone status names Jarvis and voice", status.get("persona") == "Jarvis" and status.get("voice") == created["key"], str(status))
    finally:
        phone_mod.synth_voice = orig_synth
        ph.stop()
        if old_cfg is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old_cfg
        shutil.rmtree(folder, ignore_errors=True)


def test_anywhere_and_projects():
    import shutil
    import urllib.error
    from types import SimpleNamespace
    from clicker import anywhere, config as config_mod, github_tools as gh, phone as phone_mod, phoneinstall, prompt, tools

    check("anywhere parses the free tunnel link",
          anywhere.parse_tunnel_url("INF |  https://quick-test.trycloudflare.com  |  ") == "https://quick-test.trycloudflare.com"
          and anywhere.parse_tunnel_url("no link here") == ""
          and config_mod.default_config().get("anywhere") is True)
    anywhere._state.update({"status": "running", "url": "https://quick-test.trycloudflare.com", "port": 8765})
    check("anywhere public link includes the phone code",
          anywhere.public_url("ab12") == "https://quick-test.trycloudflare.com/?code=AB12")
    anywhere.stop_tunnel()

    folder = tempfile.mkdtemp(prefix="clicker_pub_")
    old_cfg = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
    project = os.path.join(folder, "star-quest")
    os.makedirs(project)
    with open(os.path.join(project, "index.html"), "w", encoding="utf-8") as f:
        f.write("<html><head><title>Star Quest</title></head><body><h1>Play</h1></body></html>")
    try:
        made = phoneinstall.prepare_phone_install(project)
        index_text = open(os.path.join(project, "index.html"), encoding="utf-8").read()
        manifest_doc = json.load(open(os.path.join(project, "manifest.webmanifest"), encoding="utf-8"))
        again = phoneinstall.prepare_phone_install(project)
        check("phone install files are added to a web project",
              made["changed"] and not again["changed"] and manifest_doc.get("name") == "Star Quest"
              and manifest_doc.get("display") == "standalone" and os.path.isfile(os.path.join(project, "sw.js"))
              and os.path.isfile(os.path.join(project, "icon-192.png")) and os.path.isfile(os.path.join(project, "icon-512.png"))
              and "manifest.webmanifest" in index_text and "sw.js" in index_text
              and "clicker-install" in index_text and index_text.count('rel="manifest"') == 1, index_text[:120])

        calls = []
        def fake_api(method, path, token, payload=None, timeout=30):
            calls.append((method, path, payload))
            if method == "GET" and path == "/repos/testuser/star-quest":
                return 404, {"message": "Not Found"}
            if method == "POST" and path == "/user/repos":
                return 201, {"html_url": "https://github.com/testuser/star-quest"}
            if method == "POST" and path == "/repos/testuser/star-quest/pages":
                return 201, {"html_url": "https://testuser.github.io/star-quest/"}
            return 404, {"message": "Not Found"}
        git_calls = []
        def fake_git(args, cwd=None, timeout=90, input_text=None):
            git_calls.append(list(args))
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        saved = (gh._git_available, gh.check_login, gh._is_repo, gh._origin_url, gh._current_branch, gh._git,
                 gh._commit_changes, gh._local_head, gh._remote_sha, gh.api_request)
        gh._git_available = lambda: True
        gh.check_login = lambda: {"ok": True, "login": "testuser", "token": "test-token", "error": ""}
        gh._is_repo = lambda path: False
        gh._origin_url = lambda path: ""
        gh._current_branch = lambda path: ""
        gh._git = fake_git
        gh._commit_changes = lambda path, msg, login: (["index.html"], "Committed 1 changed file(s).")
        gh._local_head = lambda path: "abc123456789"
        gh._remote_sha = lambda path, branch: "abc123456789"
        gh.api_request = fake_api
        try:
            confirmed = []
            res = gh.publish_phone_project(project, confirm=lambda m: confirmed.append(m) or True)
            check("publish creates a public repo, pushes, turns on Pages and returns an install link",
                  res.get("ok") is True and res.get("url") == "https://testuser.github.io/star-quest/"
                  and res.get("repo") == "testuser/star-quest" and "Install" in res.get("message", "")
                  and "public repo" in confirmed[0] and "GitHub Pages" in confirmed[0]
                  and any(c[0] == "POST" and c[1] == "/user/repos" and c[2].get("private") is False for c in calls)
                  and any(c[0] == "POST" and c[1] == "/repos/testuser/star-quest/pages"
                          and c[2] == {"source": {"branch": "main", "path": "/"}} for c in calls)
                  and any(c[:2] == ["remote", "add"] for c in git_calls)
                  and any(c[:2] == ["push", "-u"] for c in git_calls), str((res, calls, git_calls))[:400])
            check("published link is saved for the phone page",
                  any(x.get("url") == "https://testuser.github.io/star-quest/" for x in gh.list_published()))
            refused = gh.publish_phone_project(project, confirm=lambda m: False)
            check("publish asks before changing GitHub", refused.get("ok") is False and "did not confirm" in refused.get("message", ""))
        finally:
            (gh._git_available, gh.check_login, gh._is_repo, gh._origin_url, gh._current_branch, gh._git,
             gh._commit_changes, gh._local_head, gh._remote_sha, gh.api_request) = saved

        games_dir = os.path.join(folder, "games")
        projects_dir = os.path.join(folder, "projects")
        os.makedirs(os.path.join(games_dir, "star-quest"))
        os.makedirs(os.path.join(projects_dir, "notes-app"))
        with open(os.path.join(games_dir, "star-quest", "index.html"), "w", encoding="utf-8") as f:
            f.write("<title>Star Quest</title><body>game</body>")
        with open(os.path.join(projects_dir, "notes-app", "index.html"), "w", encoding="utf-8") as f:
            f.write("<title>Notes App</title><body>notes</body>")
        env_old = {k: os.environ.get(k) for k in ("CLICKER_GAMES_DIR", "CLICKER_PROJECTS_DIR")}
        os.environ["CLICKER_GAMES_DIR"] = games_dir
        os.environ["CLICKER_PROJECTS_DIR"] = projects_dir

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        pport = sock.getsockname()[1]
        sock.close()

        class AnywhereStub:
            def __init__(self):
                self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker", "allow_commands": True}
                self.busy = False

            def remote_ask(self, text, speaker=None):
                return "Reply: " + text

        tunnel_state = {"status": "stopped", "url": "", "error": "", "port": 0, "detail": ""}
        saved_moves = (anywhere.get_status, anywhere.public_url, anywhere.start_tunnel, anywhere.stop_tunnel,
                       anywhere.find_cloudflared, gh.publish_phone_project)
        anywhere.get_status = lambda: dict(tunnel_state)
        anywhere.public_url = lambda c="": ((tunnel_state["url"].rstrip("/") + "/?code=" + str(c).upper()) if tunnel_state.get("url") else "")

        def fake_start(port, allow_download=True):
            tunnel_state.update({"status": "running", "url": "https://quick-test.trycloudflare.com", "port": port})
            return dict(tunnel_state)
        anywhere.start_tunnel = fake_start
        anywhere.stop_tunnel = lambda: (tunnel_state.update({"status": "stopped", "url": ""}) or dict(tunnel_state))
        anywhere.find_cloudflared = lambda: "/tmp/cloudflared"

        def fake_publish(path, repo="", title="", message="", confirm=None):
            url = "https://testuser.github.io/notes-app/"
            out = {"ok": True, "url": url, "repo": "testuser/notes-app", "title": title or "Notes App",
                   "message": "Published Notes App. Phone install link: " + url}
            gh.remember_published({"title": title or "Notes App", "folder": path, "repo": "testuser/notes-app",
                                   "url": url, "updated": "2026-12-19 12:00"})
            return out
        gh.publish_phone_project = fake_publish
        robin = AnywhereStub()
        ph = phone_mod.PhoneServer(robin, port=pport, code="GO1", bind="127.0.0.1", https_port=0)

        def post_json(path, payload):
            data = dict(payload)
            data["code"] = "GO1"
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (pport, path), data=json.dumps(data).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            return urllib.request.urlopen(req, timeout=8)

        ph.start()
        try:
            base = "http://127.0.0.1:%d" % pport
            page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
            check("phone page has Anywhere and My projects panels",
                  'id="anywhereBtn"' in page and 'id="anywherePanel"' in page and 'id="anywhereStart"' in page
                  and 'id="projectsBtn"' in page and 'id="projectsPanel"' in page
                  and "Publish to GitHub and install" in page and "Open a finished GitHub Pages link" in page, page[:80])
            st = json.loads(urllib.request.urlopen(base + "/api/anywhere?code=GO1", timeout=5).read().decode())
            check("anywhere status starts stopped", st.get("ok") is True and st.get("status") == "stopped" and st.get("url") == "", str(st))
            started = json.loads(post_json("/api/anywhere/start", {}).read().decode())
            st2 = json.loads(urllib.request.urlopen(base + "/api/anywhere?code=GO1", timeout=5).read().decode())
            check("phone starts the anywhere link and gets an HTTPS url with code",
                  started.get("ok") and started.get("status") == "running"
                  and st2.get("url") == "https://quick-test.trycloudflare.com/?code=GO1", str((started, st2)))
            post_json("/api/anywhere/stop", {}).read()
            st3 = json.loads(urllib.request.urlopen(base + "/api/anywhere?code=GO1", timeout=5).read().decode())
            check("phone stops the anywhere link", st3.get("status") == "stopped" and st3.get("url") == "")
            proj = json.loads(urllib.request.urlopen(base + "/api/projects?code=GO1", timeout=5).read().decode())
            local_kinds = {p.get("title"): p.get("kind") for p in proj.get("local", [])}
            check("phone lists web games and projects", proj.get("ok") and local_kinds.get("Star Quest") == "game"
                  and local_kinds.get("Notes App") == "project", str(proj)[:200])
            pub = json.loads(post_json("/api/projects/publish", {"folder": os.path.join(projects_dir, "notes-app"),
                                                                "title": "Notes App"}).read().decode())
            proj2 = json.loads(urllib.request.urlopen(base + "/api/projects?code=GO1", timeout=5).read().decode())
            check("phone publishes a project and shows the phone install link",
                  pub.get("ok") and pub.get("url") == "https://testuser.github.io/notes-app/"
                  and any(x.get("url") == pub.get("url") for x in proj2.get("published", [])), str((pub, proj2))[:240])
            outside = False
            try:
                post_json("/api/projects/publish", {"folder": folder})
            except urllib.error.HTTPError as exc:
                outside = exc.code == 400
            check("phone refuses to publish folders outside Clicker", outside)
        finally:
            ph.stop()
            (anywhere.get_status, anywhere.public_url, anywhere.start_tunnel, anywhere.stop_tunnel,
             anywhere.find_cloudflared, gh.publish_phone_project) = saved_moves
            for k, v in env_old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    finally:
        if old_cfg is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old_cfg
        shutil.rmtree(folder, ignore_errors=True)

    readme = open("README.md", encoding="utf-8").read()
    names = [t["function"]["name"] for t in tools.tool_schemas()]
    schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "github_repo"), {})
    actions = schema.get("function", {}).get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    check("anywhere and publish are explained to the AI and in README",
          "40. Anywhere link and installing projects from GitHub" in prompt.SYSTEM_PROMPT
          and "action publish" in prompt.SYSTEM_PROMPT and "publish" in actions
          and "Anywhere link" in readme and "Publish to GitHub and install" in readme
          and "Start anywhere link" in open("clicker/app.py", encoding="utf-8").read()
          and "https://github.com/cloudflare/cloudflared" in open("clicker/anywhere.py", encoding="utf-8").read())


def test_phone_assistant_and_organizer():
    import shutil
    import threading
    import time
    from types import SimpleNamespace
    from clicker import config as config_mod, phone as phone_mod, prompt, tools

    schemas = {t["function"]["name"]: t["function"] for t in tools.tool_schemas()}
    ph_schema = schemas.get("phone_assistant", {})
    actions = ph_schema.get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    check("phone assistant tool is available with organizer actions",
          "phone_assistant" in tools.CONTROL_TOOLS and "phone_assistant" in schemas
          and all(a in actions for a in ("status", "stats", "list_apps", "open_app", "app_info", "uninstall",
                                         "open_settings", "read_screen", "tap", "swipe", "back", "home",
                                         "recents", "notifications", "quick_settings")))
    main_java = open("android/java/com/clicker/app/MainActivity.java", encoding="utf-8").read()
    svc_java = open("android/java/com/clicker/app/ClickerAccessibilityService.java", encoding="utf-8").read()
    manifest = open("android/AndroidManifest.xml", encoding="utf-8").read()
    readme = open("README.md", encoding="utf-8").read()
    page_src = open("clicker/phone.py", encoding="utf-8").read()
    check("Android app has phone organizer and controls",
          all(s in main_java for s in ("phoneStats", "openPhonePanel", "openAppInfo", "uninstallApp",
                                        "phoneRecents", "phoneNotifications", "phoneQuickSettings"))
          and all(s in svc_java for s in ("GLOBAL_ACTION_RECENTS", "GLOBAL_ACTION_NOTIFICATIONS", "GLOBAL_ACTION_QUICK_SETTINGS"))
          and 'android:versionName="3.5.11"' in manifest)
    check("phone page has organizer, remote bridge and mode panel",
          all(s in page_src for s in ('id="organizeBtn"', 'id="phoneCtl"', 'id="pcStats"', 'id="pcPanels"',
                                       'id="pcSearch"', 'id="pcOrganize"', 'id="modeBtn"', 'id="modePanel"',
                                       'id="uncensoredChk"', 'id="modeSave"', "/api/phone/next", "/api/phone/done",
                                       "function phonePoll", "runPhoneCommand", "phoneStats", "openPhonePanel",
                                       "openAppInfo", "uninstallApp", "phoneRecents", "phoneQuickSettings")))
    check("phone organizer and mode are explained to the AI and in README",
          "41. Phone organizer and remote assistant" in prompt.SYSTEM_PROMPT
          and "phone_assistant" in prompt.SYSTEM_PROMPT and "Organize phone" in prompt.SYSTEM_PROMPT
          and "Organize and control your phone" in readme and "Tap **Mode** on the phone page" in readme)

    folder = tempfile.mkdtemp(prefix="clicker_phone_")
    old_cfg = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    pport = sock.getsockname()[1]
    sock.close()

    class PhoneStub:
        def __init__(self):
            self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker", "allow_commands": True,
                        "provider": "ollama", "model": "test", "uncensored": False}
            self.busy = False

        def remote_ask(self, text, speaker=None):
            return "Reply: " + text

    ph = phone_mod.PhoneServer(PhoneStub(), port=pport, code="PB1", bind="127.0.0.1", https_port=0)

    def post_json(path, payload):
        data = dict(payload)
        data["code"] = "PB1"
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (pport, path), data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(req, timeout=8)

    ph.start()
    try:
        base = "http://127.0.0.1:%d" % pport
        nxt = json.loads(urllib.request.urlopen(base + "/api/phone/next?code=PB1", timeout=5).read().decode())
        check("phone bridge starts with no pending command", nxt.get("ok") is True and nxt.get("command") is None)
        holder = {}
        def run_cmd():
            holder["result"] = ph.phone_command("stats", timeout=5)
        worker = threading.Thread(target=run_cmd)
        worker.start()
        cmd = None
        deadline = time.time() + 5
        while time.time() < deadline and worker.is_alive():
            nxt = json.loads(urllib.request.urlopen(base + "/api/phone/next?code=PB1", timeout=5).read().decode())
            if nxt.get("command"):
                cmd = nxt["command"]
                break
            time.sleep(0.1)
        check("PC Jarvis sends a phone command to the phone page",
              cmd is not None and cmd.get("action") == "stats" and bool(cmd.get("id")))
        done = json.loads(post_json("/api/phone/done", {"id": cmd["id"] if cmd else "", "result": "{\"battery\":88}"}).read().decode())
        worker.join(timeout=6)
        check("phone page result returns to PC Jarvis",
              done.get("ok") is True and holder.get("result") == "{\"battery\":88}", str((done, holder))[:200])
        m0 = json.loads(urllib.request.urlopen(base + "/api/mode?code=PB1", timeout=5).read().decode())
        ms = json.loads(post_json("/api/mode", {"uncensored": True}).read().decode())
        m1 = json.loads(urllib.request.urlopen(base + "/api/mode?code=PB1", timeout=5).read().decode())
        on_disk = json.load(open(os.path.join(folder, "config.json"), encoding="utf-8"))
        post_json("/api/mode", {"uncensored": False}).read()
        check("phone mode API reads and saves Uncensored mode honestly",
              m0.get("ok") and m0.get("uncensored") is False and m0.get("provider") == "ollama"
              and ms.get("ok") and ms.get("uncensored") is True and "Provider filters" in ms.get("message", "")
              and "Hard safety limits remain" in ms.get("message", "")
              and m1.get("uncensored") is True and on_disk.get("uncensored") is True, str((m0, ms, m1))[:240])
    finally:
        ph.stop()
        if old_cfg is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old_cfg
        shutil.rmtree(folder, ignore_errors=True)

    calls = []
    class FakePhone:
        def phone_command(self, action, params=None, timeout=25):
            calls.append((action, params, timeout))
            return "Phone says battery 88%."
    hooks = SimpleNamespace(app=SimpleNamespace(phone=FakePhone()))
    res = tools.execute_tool("phone_assistant", {"action": "open_settings", "panel": "wifi"},
                             {"allow_control": True}, hooks=hooks)
    off = tools.execute_tool("phone_assistant", {"action": "stats"}, {"allow_control": False}, hooks=hooks)
    check("phone_assistant tool routes to the phone bridge and respects PC control setting",
          res == "Phone says battery 88%." and calls and calls[0][0] == "open_settings"
          and calls[0][1].get("panel") == "wifi" and "PC control is turned off" in off, str((res, calls, off))[:200])


def test_assistant_voices():
    import shutil
    import urllib.error
    from clicker import config as config_mod, personas, phone as phone_mod, prompt, tools

    check("Siri-style, Gemini-style and Google Assistant-style assistants exist",
          all(k in personas.PERSONAS for k in ("siri", "gemini", "google"))
          and all(k in personas.PERSONA_EDGE for k in ("siri", "gemini", "google"))
          and "in the style of Siri" in personas.PERSONAS["siri"]["prompt"]
          and "in the style of Gemini" in personas.PERSONAS["gemini"]["prompt"]
          and "in the style of Google Assistant" in personas.PERSONAS["google"]["prompt"]
          and personas.edge_voice({"persona": "siri", "voice": "auto"}) == "en-US-AvaNeural"
          and personas.edge_voice({"persona": "gemini", "voice": "auto"}) == "en-US-AriaNeural"
          and personas.edge_voice({"persona": "google", "voice": "auto"}) == "en-US-JennyNeural")
    check("assistant-style voices are built in with tuning",
          all(k in personas.EDGE_VOICE_CHOICES and k in personas.EDGE_FOR_KEY for k in (
              "assistant_siri_f", "assistant_siri_m", "assistant_siri_uk", "assistant_siri_uk_m",
              "assistant_gemini_f", "assistant_gemini_m", "assistant_google_f", "assistant_google_m",
              "assistant_google_uk", "assistant_google_au", "assistant_google_in"))
          and personas.voice_settings({}, "assistant_siri_f") == ("en-US-AvaNeural", 0.96, -2)
          and personas.voice_settings({}, "assistant_gemini_f") == ("en-US-AriaNeural", 1.0, 1)
          and personas.voice_settings({}, "assistant_google_f") == ("en-US-JennyNeural", 1.04, 0)
          and len(personas.EDGE_VOICE_CHOICES) >= 50)
    phone_src = open("clicker/phone.py", encoding="utf-8").read()
    java = open("android/java/com/clicker/app/MainActivity.java", encoding="utf-8").read()
    manifest = open("android/AndroidManifest.xml", encoding="utf-8").read()
    readme = open("README.md", encoding="utf-8").read()
    check("phone page has assistant style and built-in voice pickers",
          all(s in phone_src for s in ('id="assistantSelect"', 'id="assistantSave"', 'id="deviceVoiceSelect"',
                                       'id="deviceVoiceSave"', "Phone built-in voices", "fillDeviceVoices",
                                       "deviceVoiceName", "speakWithVoice", "listDeviceVoices", "/api/persona",
                                       "clickerDeviceVoice", "Siri-style", "Gemini-style", "Google Assistant-style")))
    check("Android app lists and uses built-in phone voices",
          "listDeviceVoices" in java and "speakWithVoice" in java and "getVoices()" in java
          and 'android:versionName="3.5.11"' in manifest)
    check("assistant-style voices and honest limits are explained",
          "Siri-style, Gemini-style and Google Assistant-style voices" in prompt.SYSTEM_PROMPT
          and "not real Apple, Google or Gemini voices" in prompt.SYSTEM_PROMPT
          and "Siri-style, Gemini-style and Google Assistant-style voices and assistants" in readme)

    folder = tempfile.mkdtemp(prefix="clicker_asst_")
    old_cfg = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    pport = sock.getsockname()[1]
    sock.close()

    class AsstStub:
        def __init__(self):
            self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker", "custom_voices": []}
            self.busy = False

        def remote_ask(self, text, speaker=None):
            return "Reply: " + text

    stub = AsstStub()
    ph = phone_mod.PhoneServer(stub, port=pport, code="ASST1", bind="127.0.0.1", https_port=0)

    def post_json(path, payload):
        data = dict(payload)
        data["code"] = "ASST1"
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (pport, path), data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(req, timeout=8)

    ph.start()
    try:
        base = "http://127.0.0.1:%d" % pport
        voices = json.loads(urllib.request.urlopen(base + "/api/voices?code=ASST1", timeout=5).read().decode())
        vkeys = {v["key"] for v in voices.get("voices", [])}
        pkeys = {p["key"] for p in voices.get("personas", [])}
        check("phone voice list offers assistant-style voices and personas",
              voices.get("ok") and {"assistant_siri_f", "assistant_gemini_f", "assistant_google_f"} <= vkeys
              and {"siri", "gemini", "google"} <= pkeys and voices.get("persona_key") == "jarvis",
              str(voices)[:160])
        picked = json.loads(post_json("/api/persona", {"persona": "gemini"}).read().decode())
        saved = json.load(open(os.environ["CLICKER_CONFIG"], encoding="utf-8"))
        status = json.loads(urllib.request.urlopen(base + "/api/status?code=ASST1", timeout=5).read().decode())
        bad = False
        try:
            post_json("/api/persona", {"persona": "not-a-style"})
        except urllib.error.HTTPError as exc:
            bad = exc.code == 400
        check("phone switches assistant style to Gemini-style and refuses unknown style",
              picked.get("ok") and picked.get("persona") == "gemini" and "Gemini-style" in picked.get("label", "")
              and stub.cfg.get("persona") == "gemini" and saved.get("persona") == "gemini"
              and status.get("persona") == "Gemini-style" and bad, str((picked, status, bad))[:200])
    finally:
        ph.stop()
        if old_cfg is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old_cfg
        shutil.rmtree(folder, ignore_errors=True)


def test_multiple_workflows():
    import shutil
    import urllib.error
    from types import SimpleNamespace
    from clicker import app as app_mod, memory, phone as phone_mod, prompt, tools, workflows

    folder = tempfile.mkdtemp(prefix="clicker_workflows_")
    old_env = os.environ.get("CLICKER_WORKFLOWS")
    old_cfg = os.environ.get("CLICKER_CONFIG")
    os.environ["CLICKER_WORKFLOWS"] = os.path.join(folder, "workflows.json")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
    try:
        first = workflows.create("Fix the repo menu", name="Repo fix", repo="owner/my-game", folder="C:/work/game")
        check("workflow is saved with dot color, repo and folder",
              first.get("id", "").startswith("w") and first.get("status") == "active"
              and first.get("color", "").startswith("#") and first.get("repo") == "owner/my-game"
              and first.get("folder") == "C:/work/game" and workflows.get(first["id"])["name"] == "Repo fix"
              and any(w["id"] == first["id"] for w in workflows.active_workflows()))
        words = workflows.next_prompt(first)
        check("workflow prompt includes GitHub repo, folder and round markers",
              "Fix the repo menu" in words and "owner/my-game" in words and "C:/work/game" in words
              and "[WORKFLOW_DONE]" in words and "[WORKFLOW_BLOCKED]" in words and "Round: 1" in words
              and "rounds" in words)
        state, clean = workflows.parse_result("Menu fixed. [WORKFLOW_DONE]")
        check("workflow done and blocked markers parse and clean up",
              state == "done" and clean == "Menu fixed." and "WORKFLOW" not in clean
              and workflows.parse_result("Please log in. [WORKFLOW_BLOCKED]")[0] == "blocked"
              and workflows.parse_result("Working on it")[0] == "continue")
        workflows.delete(first["id"])

        class FakeBar:
            def __init__(self):
                self.status = ""
            def set_status(self, text, error=False):
                self.status = text
        class FakeRoot:
            def __init__(self):
                self.afters = []
            def after(self, delay, fn):
                self.afters.append((delay, fn))

        fake = object.__new__(app_mod.ClickerApp)
        fake.cfg = {"persona": "jarvis"}
        fake.store = memory.MemoryStore(os.path.join(folder, "memory.json"))
        fake.busy = False
        fake.tutorial_step = None
        fake.settings_win = None
        fake.closed_by_user = False
        fake.panel_win = None
        fake._workflow_id = ""
        fake._workflow_errors = 0
        fake._workflow_cursor = 0
        fake.bar = FakeBar()
        fake.root = FakeRoot()
        fake.started = []
        fake.start_task = lambda text, prompt_bar=True, kind="ask", routine_id=None: fake.started.append(
            (text, prompt_bar, kind))
        w1 = workflows.create("Polish the game art", name="Game art")["id"]
        w2 = workflows.create("Update the README", name="Docs", repo="owner/docs")["id"]
        out = app_mod.ClickerApp.begin_workflow(fake, w1)
        check("workflow begins and runs its first round as a workflow task",
              "running" in out and fake._workflow_id == w1 and len(fake.started) == 1
              and fake.started[0][1] is False and fake.started[0][2] == "workflow"
              and "Polish the game art" in fake.started[0][0] and workflows.get(w1)["round"] == 1)
        app_mod.ClickerApp._workflow_round_done(fake, "continue", "First art pass done.")
        check("finished workflow round schedules the next workflow turn",
              fake._workflow_id == "" and workflows.get(w1)["status"] == "active"
              and workflows.get(w1)["last_result"] == "First art pass done."
              and fake.root.afters and fake.root.afters[-1][1].__name__ == "_workflow_tick")
        fake.root.afters[-1][1]()
        check("second active workflow gets its turn",
              fake._workflow_id == w2 and len(fake.started) == 2 and "Update the README" in fake.started[-1][0]
              and workflows.get(w2)["round"] == 1 and "owner/docs" in fake.started[-1][0], str(fake.started[-1])[:180])
        app_mod.ClickerApp._workflow_round_done(fake, "continue", "README updated.")
        fake.root.afters[-1][1]()
        check("workflows take turns round by round", fake._workflow_id == w1 and len(fake.started) == 3
              and workflows.get(w1)["round"] == 2)
        app_mod.ClickerApp._workflow_round_done(fake, "done", "Art polished.")
        check("workflow stops when its goal is done", workflows.get(w1)["status"] == "done"
              and "done" in fake.bar.status.lower())
        app_mod.ClickerApp.pause_workflow(fake, w2)
        check("workflow can be paused", workflows.get(w2)["status"] == "paused")
        app_mod.ClickerApp.resume_workflow(fake, w2)
        check("paused workflow can resume", workflows.get(w2)["status"] == "active"
              and fake._workflow_id == w2)
        app_mod.ClickerApp.stop_workflow(fake, w2)
        check("workflow can be stopped", workflows.get(w2)["status"] == "stopped" and fake._workflow_id == "")
        w3 = workflows.create("Check the store page", name="Store")["id"]
        app_mod.ClickerApp.begin_workflow(fake, w3)
        app_mod.ClickerApp._workflow_cancelled(fake)
        check("stopping the bar pauses the running workflow", workflows.get(w3)["status"] == "paused"
              and fake._workflow_id == "")
        w4 = workflows.create("Try the build", name="Build")["id"]
        app_mod.ClickerApp.begin_workflow(fake, w4)
        app_mod.ClickerApp._workflow_round_failed(fake, "error 1")
        app_mod.ClickerApp._workflow_round_failed(fake, "error 2")
        app_mod.ClickerApp._workflow_round_failed(fake, "error 3")
        check("workflow blocks after three errors and tells the user",
              workflows.get(w4)["status"] == "blocked" and fake._workflow_id == ""
              and "blocked" in fake.bar.status.lower())
        app_mod.ClickerApp.delete_workflow(fake, w4)
        check("workflow can be deleted", workflows.get(w4) is None)

        cfg = {"allow_control": True, "allow_files": True, "allow_commands": True}
        hooks = SimpleNamespace(app=None)
        out = tools.execute_tool("workflow", {"action": "start", "goal": "Make a release note", "name": "Notes",
                                             "repo": "owner/app", "folder": "C:/work/app"}, cfg, hooks)
        made = [w for w in workflows.list_workflows() if w.get("goal") == "Make a release note"]
        check("workflow tool starts and saves a workflow with repo and folder",
              "Saved workflow" in out and made and made[0].get("repo") == "owner/app"
              and made[0].get("folder") == "C:/work/app", out)
        listed = tools.execute_tool("workflow", {"action": "list"}, cfg, hooks)
        check("workflow tool lists workflows", "Workflows:" in listed and "Make a release note" in listed, listed[:180])
        wid = made[0]["id"]
        paused = tools.execute_tool("workflow", {"action": "pause", "id": wid}, cfg, hooks)
        resumed = tools.execute_tool("workflow", {"action": "resume", "id": wid}, cfg, hooks)
        stopped = tools.execute_tool("workflow", {"action": "stop", "id": wid}, cfg, hooks)
        deleted = tools.execute_tool("workflow", {"action": "delete", "id": wid}, cfg, hooks)
        check("workflow tool pauses, resumes, stops and deletes by id",
              "Paused workflow" in paused and "is active" in resumed and "Stopped workflow" in stopped
              and "Deleted workflow" in deleted and workflows.get(wid) is None,
              str((paused, resumed, stopped, deleted))[:240])

        schema = next((t for t in tools.tool_schemas() if t.get("function", {}).get("name") == "workflow"), {})
        desc = schema.get("function", {}).get("description", "")
        enum = schema.get("function", {}).get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
        check("workflow tool and prompt explain multiple workflows and GitHub",
              all(a in enum for a in ("start", "list", "status", "pause", "resume", "stop", "delete"))
              and all(word in desc for word in ("multiple", "GitHub", "turns", "phone"))
              and "42. Multiple workflows" in prompt.SYSTEM_PROMPT
              and "take turns" in prompt.SYSTEM_PROMPT and "github_repo" in prompt.SYSTEM_PROMPT)
        readme = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md"), encoding="utf-8").read()
        check("README explains multiple workflows, dots, turns and phone/PC control",
              "Multiple workflows with status dots" in readme and "take turns" in readme
              and "Workflows" in readme and "GitHub" in readme)
        workflows._save([])

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        pport = sock.getsockname()[1]
        sock.close()

        class WorkflowStub:
            def __init__(self):
                self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker"}
                self.busy = False
                self._workflow_id = ""

            def remote_ask(self, text, speaker=None):
                return "Reply: " + text

        stub = WorkflowStub()
        ph = phone_mod.PhoneServer(stub, port=pport, code="WF1", bind="127.0.0.1", https_port=0)

        def post_json(path, payload):
            data = dict(payload)
            data["code"] = "WF1"
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (pport, path), data=json.dumps(data).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            return urllib.request.urlopen(req, timeout=8)

        ph.start()
        try:
            base = "http://127.0.0.1:%d" % pport
            main_page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8", "replace")
            check("phone main page has a Workflows button and chip",
                  'id="workflowsBtn"' in main_page and "/workflows?code=" in main_page
                  and "My workflows" in main_page and "Show me my workflows" in main_page)
            empty = json.loads(urllib.request.urlopen(base + "/api/workflows?code=WF1", timeout=5).read().decode())
            check("phone workflows API starts empty", empty.get("ok") is True and empty.get("workflows") == [])
            added = json.loads(post_json("/api/workflows/add", {"name": "Phone job", "goal": "Fix the footer",
                                                               "repo": "owner/site", "folder": "C:/site"}).read().decode())
            wid = added.get("workflow", {}).get("id", "")
            listed = json.loads(urllib.request.urlopen(base + "/api/workflows?code=WF1", timeout=5).read().decode())
            check("phone creates a workflow with repo and folder",
                  added.get("ok") and wid.startswith("w") and added["workflow"].get("status") == "active"
                  and added["workflow"].get("repo") == "owner/site" and any(w.get("id") == wid for w in listed.get("workflows", [])))
            page = urllib.request.urlopen(base + "/workflows?code=WF1", timeout=5).read().decode("utf-8", "replace")
            check("phone workflows page has dots, form and live controls",
                  all(s in page for s in ("Workflows", "Create workflow", 'id="wfGoal"', 'id="wfRepo"',
                                           'id="wfFolder"', "wfList", ".dot{", "/api/workflows/control",
                                           "Pause", "Delete", "New workflow")))
            paused = json.loads(post_json("/api/workflows/control", {"id": wid, "action": "pause"}).read().decode())
            check("phone pauses a workflow", paused.get("ok") and paused.get("workflow", {}).get("status") == "paused", str(paused)[:160])
            resumed = json.loads(post_json("/api/workflows/control", {"id": wid, "action": "run"}).read().decode())
            check("phone resumes a workflow", resumed.get("ok") and resumed.get("workflow", {}).get("status") == "active")
            removed = json.loads(post_json("/api/workflows/control", {"id": wid, "action": "delete"}).read().decode())
            after = json.loads(urllib.request.urlopen(base + "/api/workflows?code=WF1", timeout=5).read().decode())
            check("phone deletes a workflow", removed.get("ok") and removed.get("deleted") is True
                  and not any(w.get("id") == wid for w in after.get("workflows", [])))
        finally:
            ph.stop()
    except Exception as exc:
        check("workflow test block ran", False, repr(exc))
    finally:
        if old_env is None:
            os.environ.pop("CLICKER_WORKFLOWS", None)
        else:
            os.environ["CLICKER_WORKFLOWS"] = old_env
        if old_cfg is None:
            os.environ.pop("CLICKER_CONFIG", None)
        else:
            os.environ["CLICKER_CONFIG"] = old_cfg
        shutil.rmtree(folder, ignore_errors=True)


def test_jarvis_home_and_briefing():
    import shutil
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from clicker import homekit, prompt, tools

    schemas = {t["function"]["name"]: t["function"] for t in tools.tool_schemas()}
    ha_schema = schemas.get("home_assistant", {})
    actions = ha_schema.get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    readme = open("README.md", encoding="utf-8").read()
    panel_src = open("clicker/panel.py", encoding="utf-8").read()
    phone_src = open("clicker/phone.py", encoding="utf-8").read()
    standalone = open("android/assets/standalone.html", encoding="utf-8").read()
    check("phone pages have Brief me and local Briefing quick actions",
          '>Brief me</button>' in phone_src and 'data-action="Briefing"' in standalone
          and "showLocalBriefing" in standalone and "daily briefing" in standalone)
    check("Jarvis smart home and daily briefing tools are available",
          "daily_briefing" in schemas and "home_assistant" in schemas
          and all(a in actions for a in ("status", "list", "state", "on", "off", "toggle",
                                         "brightness", "temperature", "scene", "script", "service")))
    check("Jarvis smart home, briefing and app search are explained to the AI and in README",
          "43. Jarvis smart home, daily briefing and PC apps" in prompt.SYSTEM_PROMPT
          and "daily_briefing" in prompt.SYSTEM_PROMPT and "home_assistant" in prompt.SYSTEM_PROMPT
          and "Smart home with Home Assistant" in readme and "Daily briefing" in readme
          and "Open almost any PC app by name" in readme and "HOME_ASSISTANT_TOKEN" in readme)
    check("panel Home has Brief me, Smart home and What can you do controls",
          all(s in panel_src for s in ('self.brief_me', 'self.smart_home_settings', 'self.what_can_you_do',
                                        'Brief me', 'Smart home', 'What can you do?',
                                        '"ha_url"', '"ha_token"', 'Long-lived access token')))
    check("config has smart home fields with env fallbacks",
          "ha_url" in open("clicker/config.py", encoding="utf-8").read()
          and "ha_token" in open("clicker/config.py", encoding="utf-8").read()
          and "HOME_ASSISTANT_URL" in open("clicker/config.py", encoding="utf-8").read()
          and "HOME_ASSISTANT_TOKEN" in open("clicker/config.py", encoding="utf-8").read())

    env_keys = ("HOME_ASSISTANT_URL", "HOME_ASSISTANT_TOKEN", "HASS_URL", "HASS_TOKEN")
    old_env = {k: os.environ.get(k) for k in env_keys}
    for k in env_keys:
        os.environ.pop(k, None)
    try:
        unset = tools.execute_tool("home_assistant", {"action": "status"}, {"ha_url": "", "ha_token": ""})
        check("smart home explains setup when not configured",
              "not set up" in unset and "Panel > Home > Smart home" in unset)
        os.environ["HOME_ASSISTANT_URL"] = "http://env-ha.local:8123"
        os.environ["HOME_ASSISTANT_TOKEN"] = "envtoken"
        url, token = homekit.settings({})
        check("smart home settings read environment fallback",
              url == "http://env-ha.local:8123" and token == "envtoken")
        for k in env_keys:
            os.environ.pop(k, None)

        seen = []

        class HAHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                seen.append((self.command, self.path, self.headers.get("Authorization"), None))
                if self.path == "/api/config":
                    self._reply(200, {"location_name": "Stark Tower", "version": "2026.5"})
                elif self.path == "/api/states":
                    self._reply(200, [
                        {"entity_id": "light.kitchen", "state": "off", "attributes": {"friendly_name": "Kitchen Light"}},
                        {"entity_id": "switch.fan", "state": "off", "attributes": {"friendly_name": "Fan"}},
                    ])
                elif self.path == "/api/states/light.kitchen":
                    self._reply(200, {"entity_id": "light.kitchen", "state": "on",
                                      "attributes": {"friendly_name": "Kitchen Light", "brightness": 76}})
                else:
                    self._reply(404, {"message": "not found"})

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size).decode("utf-8", "replace")
                seen.append((self.command, self.path, self.headers.get("Authorization"), body))
                self._reply(200, [])

        server = HTTPServer(("127.0.0.1", 0), HAHandler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cfg = {"ha_url": "http://127.0.0.1:%d/" % port, "ha_token": "secret"}
        try:
            st = homekit.execute_tool("status", {}, cfg)
            listed = homekit.execute_tool("list", {"domain": "light"}, cfg)
            changed = homekit.execute_tool("on", {"entity_id": "light.kitchen"}, cfg)
            bright = homekit.execute_tool("brightness", {"entity_id": "light.kitchen", "brightness": 30}, cfg)
            check("home assistant status and device list work over HTTP",
                  "Stark Tower" in st and "2026.5" in st and "Kitchen Light" in listed
                  and "light.kitchen" in listed and "switch.fan" not in listed, str((st, listed))[:200])
            check("home assistant turn on and brightness send real service calls",
                  "Kitchen Light" in changed and "on" in changed and "brightness 30%" in bright
                  and any(m == "POST" and p == "/api/services/light/turn_on"
                          and json.loads(b or "{}").get("entity_id") == "light.kitchen"
                          for m, p, a, b in seen)
                  and any(m == "POST" and p == "/api/services/light/turn_on"
                          and json.loads(b or "{}").get("brightness_pct") == 30.0
                          for m, p, a, b in seen)
                  and all(a == "Bearer secret" for m, p, a, b in seen), str(seen)[:300])
            blocked = ""
            try:
                homekit.execute_tool("off", {"entity_id": "lock.front_door"}, cfg)
            except homekit.HomeError as exc:
                blocked = str(exc)
            check("home assistant blocks door locks for safety", "blocked" in blocked.lower())
            bad = ""
            try:
                homekit.execute_tool("state", {"entity_id": "light.missing"}, cfg)
            except homekit.HomeError as exc:
                bad = str(exc)
            check("home assistant gives a friendly error for a missing device", "404" in bad or "could not find" in bad.lower())
        finally:
            server.shutdown()
            server.server_close()

        orig_weather = tools.get_weather
        tools.get_weather = lambda city, cfg=None: "Sunny, 21 C."
        try:
            brief = tools.daily_briefing("Paris", {"ha_url": "", "ha_token": ""}, name="Alex")
        finally:
            tools.get_weather = orig_weather
        check("daily briefing gathers greeting, weather, PC, reminders and smart home status",
              "Alex." in brief and "Weather for Paris: Sunny, 21 C." in brief
              and "PC:" in brief and "Reminders and tasks:" in brief
              and "Smart home: not set up" in brief, brief[:300])

        folder = tempfile.mkdtemp(prefix="clicker_startmenu_")
        try:
            open(os.path.join(folder, "Spotify.lnk"), "wb").write(b"x")
            open(os.path.join(folder, "Microsoft Word.lnk"), "wb").write(b"x")
            open(os.path.join(folder, "Other.url"), "wb").write(b"x")
            check("start menu app search finds exact and partial names",
                  os.path.basename(tools.find_start_menu_app("Spotify", [folder])) == "Spotify.lnk"
                  and os.path.basename(tools.find_start_menu_app("word", [folder])) == "Microsoft Word.lnk"
                  and tools.find_start_menu_app("No Such App", [folder]) == "")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

        opened = []
        orig_find = tools.find_start_menu_app
        orig_start = os.startfile
        tools.find_start_menu_app = lambda name: r"C:\Fake\Start Menu\Spotify.lnk" if name.lower() == "spotify" else ""
        os.startfile = lambda path: opened.append(path)
        try:
            result = tools.execute_tool("open_app", {"name": "Spotify"}, {"allow_control": True})
        finally:
            tools.find_start_menu_app = orig_find
            os.startfile = orig_start
        check("open_app launches an installed app from a Start Menu shortcut",
              "Opened Spotify from the Start Menu" in result and opened and opened[0].endswith("Spotify.lnk"), str((result, opened)))
    finally:
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_personal_assistant_features():
    import shutil
    import socket as socket_mod
    from clicker import config as config_mod, devices, notebook, pet, prompt, tools, pet as pet_mod

    schemas = {t["function"]["name"]: t["function"] for t in tools.tool_schemas()}
    notes_actions = schemas.get("notes", {}).get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    sched_actions = schemas.get("schedule", {}).get("parameters", {}).get("properties", {}).get("action", {}).get("enum", [])
    check("personal assistant tools are available",
          all(a in notes_actions for a in ("add", "list", "search", "missed", "seen", "delete"))
          and all(a in sched_actions for a in ("add", "list", "today", "delete")) and "device_status" in schemas)
    readme = open("README.md", encoding="utf-8").read()
    panel_src = open("clicker/panel.py", encoding="utf-8").read()
    app_src = open("clicker/app.py", encoding="utf-8").read()
    pet_src = open("clicker/pet.py", encoding="utf-8").read()
    phone_src = open("clicker/phone.py", encoding="utf-8").read()
    standalone = open("android/assets/standalone.html", encoding="utf-8").read()
    manifest = open("android/AndroidManifest.xml", encoding="utf-8").read()
    main_java = open("android/java/com/clicker/app/MainActivity.java", encoding="utf-8").read()
    check("personal assistant features are explained to the AI and in README",
          "44. Personal assistant: notes, schedule, missed calls, devices, avatars and folders" in prompt.SYSTEM_PROMPT
          and all(s in prompt.SYSTEM_PROMPT for s in ("notes tool", "schedule tool", "device_status", "robot", "Clicker folder"))
          and all(s in readme for s in ("Notes, meetings and missed calls", "Device status from PC, phone and tablet",
                                         "Avatars", "Your own Clicker folder")))
    check("PC panel, Settings, pet and folders support avatars and custom output folder",
          "Notes & meetings" in panel_src and "def notes_click" in panel_src
          and all(s in app_src for s in ("self.avatar_var", "self.base_dir_var", "browse_base_dir", '"base_dir"', "avatar_shape"))
          and all(s in pet_src for s in ("self.shape", "def set_shape", "def _draw_shape", "hexagon", "diamond", "star", "shield", "robot"))
          and config_mod.AVATAR_SHAPES == ("orb", "hexagon", "diamond", "star", "shield", "robot"))
    check("phone page has notes, meetings, avatar and device status controls",
          all(s in phone_src for s in ('id="notesBtn"', 'id="avatarBtn"', 'id="notesPanel"', 'id="avatarPanel"',
                                       "/api/notes/add", "/api/events/add", "/api/missed/sync", "/api/avatar",
                                       "/api/device/status", "sendDeviceStatus", "applyAvatar", ".jorb.av-hexagon")))
    check("Android standalone has local notes, schedule, missed calls and avatars",
          all(s in standalone for s in ('data-action="Notes"', 'data-action="Schedule"', 'data-action="Missed calls"',
                                        'data-action="Avatar"', 'id="notesPanel"', 'id="avatarPanel"',
                                        "AVATAR_SHAPES", "loadNotebook", "syncLocalMissedCalls", "missedCalls",
                                        "applyAvatar", ".orb.av-star")))
    check("Android app asks for call log permission and reads missed calls",
          'android:versionName="3.5.11"' in manifest and 'android:versionCode="19"' in manifest
          and "READ_CALL_LOG" in manifest and "missedCalls()" in main_java
          and "CallLog.Calls.MISSED_TYPE" in main_java and "requestPermissions" in main_java)
    from clicker import theme as theme_mod
    try:
        from clicker import phone as phone_mod_local
        plain = "<style>h1{color:#22d3ee}body{background:#030a14;border-color:rgba(34,211,238,.4)}</style>"
        colored = phone_mod_local.colorize_page(plain, theme_mod.palette("red"))
        main_red = phone_mod_local.themed_page("", theme_mod.palette("red"), {"accent": "red"})
        check("phone pages recolor all themes, not only the main chat",
              "#f87171" in colored and "#22d3ee" not in colored
              and main_red.count("#f87171") > 3 and 'data-accent="red"' in main_red
              and "#7dd3fc" not in main_red)
    except Exception as exc:
        check("phone pages recolor all themes, not only the main chat", False, repr(exc))
    style_block = standalone.split("<style>", 1)[1].split("</style>", 1)[0]
    check("standalone phone app changes color with Clicker accent",
          'data-action="Color"' in standalone and 'id="colorPanel"' in standalone
          and "CLICKER_THEMES" in standalone and "function applyTheme" in standalone
          and "--core-rgb" in standalone and "__CLICKER_THEMES__" not in standalone
          and "#22d3ee" not in style_block and "var(--core)" in style_block
          and "#0e7490" not in style_block)
    check("folder routing is wired through config, tools, projects, coding and phone",
          "def output_dir" in open("clicker/config.py", encoding="utf-8").read()
          and "output_dir" in open("clicker/projectkit.py", encoding="utf-8").read()
          and "output_dir" in open("clicker/coding.py", encoding="utf-8").read()
          and "config_mod.output_dir" in phone_src
          and "output_dir(\"projects\"" in open("clicker/tools.py", encoding="utf-8").read())

    env_keys = ("CLICKER_NOTEBOOK", "CLICKER_DEVICES", "CLICKER_GAMES_DIR", "CLICKER_OUTPUT_DIR")
    old_env = {k: os.environ.get(k) for k in env_keys}
    folder = tempfile.mkdtemp(prefix="clicker_personal_")
    os.environ["CLICKER_NOTEBOOK"] = os.path.join(folder, "notebook.json")
    os.environ["CLICKER_DEVICES"] = os.path.join(folder, "devices.json")
    for key in ("CLICKER_GAMES_DIR", "CLICKER_OUTPUT_DIR"):
        os.environ.pop(key, None)
    try:
        first = notebook.add_note("Buy milk and call Sam")
        notebook.add_note("Project deadline Friday", kind="info")
        found = notebook.list_notes(query="milk")
        check("notes save, search and load",
              len(found) == 1 and found[0]["id"] == first["id"] and len(notebook.list_notes()) == 2
              and "Buy milk and call Sam" in notebook.describe_notes(found))
        missed, added_one = notebook.add_missed_call("+15551234", "Test Caller", when="2026-12-19 09:15")
        again, added_again = notebook.add_missed_call("+15551234", "Test Caller", when="2026-12-19 09:15")
        check("missed calls are saved once and start unseen",
              added_one is True and added_again is False and again["id"] == missed["id"]
              and len(notebook.missed_calls(unseen_only=True)) == 1
              and notebook.missed_calls()[0]["text"] == "Missed call from Test Caller (+15551234)")
        marked = notebook.mark_missed_seen([missed["id"]])
        check("missed calls can be marked seen", marked == 1 and len(notebook.missed_calls(unseen_only=True)) == 0)
        notebook.add_missed_call("+15559999", "Brief Caller", when=datetime.now().strftime("%Y-%m-%d %H:%M"))
        ev = notebook.add_event("Team standup", (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
                                location="Room A", notes="Bring slides")
        dec = notebook.add_event("Dentist", "2026-12-25 14:30", end="2026-12-25 15:15")
        listed = notebook.list_events(day="2026-12-25")
        bad_day = False
        try:
            notebook.add_event("Bad", "2026-12-25 15:00", end="2026-12-25 14:00")
        except ValueError:
            bad_day = True
        check("schedule events add, list by day and validate times",
              listed and listed[0]["id"] == dec["id"] and listed[0]["title"] == "Dentist"
              and notebook.today_events()[0]["id"] == ev["id"] and bad_day
              and notebook.delete_event(dec["id"]) is True and notebook.list_events(day="2026-12-25") == [])
        tool_note = tools.execute_tool("notes", {"action": "add", "text": "Tool note about budget"}, {})
        tool_events = tools.execute_tool("schedule", {"action": "today"}, {})
        tool_missed = tools.execute_tool("notes", {"action": "missed"}, {})
        check("notes and schedule tools return readable results",
              "Saved note" in tool_note and "Team standup" in tool_events and "Brief Caller" in tool_missed)

        devices.report_device("dev-test-1", "Galaxy Test", kind="phone", platform="Android 15",
                              data={"battery": 80, "charging": True, "storage_free_gb": 12.5,
                                    "storage_total_gb": 128, "apps": 42, "model": "Galaxy Test"})
        summary = devices.devices_summary()
        tool_dev = tools.execute_tool("device_status", {"action": "list"}, {})
        check("device status reports phone battery, storage and online state",
              "Galaxy Test" in summary and "battery 80% (charging)" in summary
              and "12.5 GB free of 128 GB" in summary and "Galaxy Test" in tool_dev)
        brief = tools.daily_briefing("", {"ha_url": "", "ha_token": ""}, name="Alex")
        check("daily briefing includes schedule, unseen missed calls, notes and devices",
              "Team standup" in brief and "You missed 1 call" in brief and "Brief Caller" in brief
              and "Tool note about budget" in brief and "Galaxy Test" in brief, brief[:500])

        base = os.path.join(folder, "ClickerBase")
        dirs_ok = (config_mod.output_dir("games", {"base_dir": base}) == os.path.join(base, "Games")
                   and config_mod.output_dir("projects", {"base_dir": base}) == os.path.join(base, "Projects")
                   and config_mod.output_dir("designs", {"base_dir": base}) == os.path.join(base, "Designs")
                   and config_mod.output_dir("pictures", {"base_dir": base}) == os.path.join(base, "Pictures") 
                   and config_mod.output_dir("models", {"base_dir": base}) == os.path.join(base, "Models"))
        made = tools.execute_tool("create_project", {"idea": "A small notes app", "title": "Folder Check", "kind": "python"},
                                  {"base_dir": base})
        check("custom Clicker folder controls output folders and project creation",
              dirs_ok and os.path.isdir(os.path.join(base, "Projects", "folder-check"))
              and "Folder Check" in made, made[:200])

        # Phone API: notes, events, missed calls, avatar and device heartbeat.
        notebook.mark_missed_seen()
        from clicker import phone as phone_mod
        sock = socket_mod.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        class PetStub:
            def __init__(self):
                self.shape = "orb"
            def set_shape(self, shape):
                self.shape = shape

        class PhoneStub:
            def __init__(self):
                self.cfg = {"persona": "jarvis", "voice": "auto", "accent": "clicker", "allow_commands": True,
                            "provider": "ollama", "model": "test", "uncensored": False, "avatar": "orb"}
                self.busy = False
                self.pet = PetStub()
            def remote_ask(self, text, speaker=None):
                return "Reply: " + text

        stub = PhoneStub()
        ph = phone_mod.PhoneServer(stub, port=port, code="PA1", bind="127.0.0.1", https_port=0)

        def post_json(path, payload):
            data = dict(payload)
            data["code"] = "PA1"
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(data).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            return urllib.request.urlopen(req, timeout=8)

        ph.start()
        try:
            base_url = "http://127.0.0.1:%d" % port
            status = json.loads(urllib.request.urlopen(base_url + "/api/status?code=PA1", timeout=5).read().decode())
            changed_avatar = json.loads(post_json("/api/avatar", {"avatar": "star"}).read().decode())
            note_res = json.loads(post_json("/api/notes/add", {"text": "Phone note"}).read().decode())
            ev_res = json.loads(post_json("/api/events/add", {"title": "Phone meeting", "start": "2026-12-21 09:00"}).read().decode())
            sync1 = json.loads(post_json("/api/missed/sync", {"calls": [{"number": "+15550001", "name": "Phone Caller", "when": "1766131200000"}]}).read().decode())
            sync2 = json.loads(post_json("/api/missed/sync", {"calls": [{"number": "+15550001", "name": "Phone Caller", "when": "1766131200000"}]}).read().decode())
            seen_res = json.loads(post_json("/api/missed/seen", {}).read().decode())
            theme_res = json.loads(post_json("/api/theme", {"accent": "red"}).read().decode())
            book = json.loads(post_json("/api/notebook", {}).read().decode())
            dev_res = json.loads(post_json("/api/device/status", {"device_id": "tablet-test", "name": "Tablet Test", "kind": "tablet",
                                                                   "platform": "Android 15", "data": {"battery": 55, "charging": False,
                                                                   "storage_free_gb": 20, "storage_total_gb": 64}}).read().decode())
            found_tablet = any(d.get("name") == "Tablet Test" and d.get("kind") == "tablet" and d.get("battery") == 55
                               for d in devices.list_devices())
            check("phone API saves notes and meetings and serves the notebook",
                  status.get("avatar") == "orb" and note_res.get("ok") and ev_res.get("ok")
                  and any(n.get("text") == "Phone note" for n in book.get("notes", []))
                  and any(e.get("title") == "Phone meeting" for e in book.get("events", [])))
            check("phone API syncs missed calls once and marks them seen",
                  sync1.get("added") == 1 and sync2.get("added") == 0 and seen_res.get("marked") == 1
                  and any(m.get("text") == "Missed call from Phone Caller (+15550001)" and m.get("seen") for m in book.get("missed", [])))
            check("phone API changes the avatar and reports tablet status",
                  changed_avatar.get("avatar") == "star" and stub.cfg.get("avatar") == "star"
                  and stub.pet.shape == "star" and dev_res.get("ok") and found_tablet)
            check("phone color API changes the active Clicker palette",
                  theme_res.get("ok") and theme_res.get("accent") == "red"
                  and theme_res.get("palette", {}).get("core") == "#f87171"
                  and stub.cfg.get("accent") == "red", str(theme_res)[:200])
        finally:
            ph.stop()
    except Exception as exc:
        check("personal assistant test block ran", False, repr(exc))
    finally:
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(folder, ignore_errors=True)


def test_jarvis_core():
    import shutil
    from clicker import ai as ai_mod, knowledge, localai, localcmd, mcp, media, memory, news, prompt, research, timers, tools

    cfg = {"allow_files": True, "allow_control": True, "allow_commands": True}
    schemas = {t["function"]["name"] for t in tools.tool_schemas()}
    check("Jarvis Core tools are available",
          all(name in schemas for name in ("timer", "get_news", "media", "knowledge", "deep_research", "local_ai", "mcp")))
    readme = open("README.md", encoding="utf-8").read()
    check("Jarvis Core is explained to the AI and in README",
          "45. Jarvis Core" in prompt.SYSTEM_PROMPT
          and all(s in prompt.SYSTEM_PROMPT for s in ("timer", "get_news", "deep_research", "local_ai", "mcp", "knowledge"))
          and all(s in readme for s in ("Jarvis Core", "MCP tools", "Local document knowledge base", "Timers and Pomodoro",
                                         "Deep research reports", "Local Ollama control", "Offline speech-to-text")))

    folder = tempfile.mkdtemp(prefix="clicker_core_")
    env_keys = ("CLICKER_KNOWLEDGE", "CLICKER_MEMORY", "CLICKER_MCP")
    old_env = {key: os.environ.get(key) for key in env_keys}
    os.environ["CLICKER_KNOWLEDGE"] = os.path.join(folder, "knowledge.json")
    os.environ["CLICKER_MEMORY"] = os.path.join(folder, "memory.json")
    os.environ["CLICKER_MCP"] = os.path.join(folder, "mcp.json")
    memory.reset_store()
    try:
        saved = tools.execute_tool("knowledge", {"action": "add_text", "title": "Arc reactor notes",
                                                 "text": "The blue arc reactor uses a palladium core and a red outer ring for Jarvis armor."}, cfg)
        found = tools.execute_tool("knowledge", {"action": "search", "query": "palladium core"}, cfg)
        check("knowledge base saves and searches documents",
              "Saved to the knowledge base" in saved and "Arc reactor notes" in found and "palladium" in found.lower(),
              str((saved, found))[:220])
        doc_path = os.path.join(folder, "rocket.md")
        open(doc_path, "w", encoding="utf-8").write("# Rocket\nLaunch checklist: fuel, guidance, weather and range safety.")
        learned = tools.execute_tool("knowledge", {"action": "add_file", "path": doc_path}, cfg)
        found_file = tools.execute_tool("knowledge", {"action": "search", "query": "launch checklist"}, cfg)
        listed = tools.execute_tool("knowledge", {"action": "list"}, cfg)
        check("knowledge base learns files and lists documents",
              "rocket.md" in learned and "fuel" in found_file.lower() and "Arc reactor notes" in listed and "rocket.md" in listed,
              str((learned, found_file, listed))[:240])
        doc_id = knowledge.list_documents()[0]["id"]
        deleted = tools.execute_tool("knowledge", {"action": "delete", "id": doc_id}, cfg)
        check("knowledge base deletes a document by id", "Deleted knowledge document" in deleted, deleted)

        started = tools.execute_tool("timer", {"action": "start", "minutes": 5, "label": "Tea"}, cfg)
        check("timer tool starts a timer", "is set for 5 minutes" in started and "Tea" in started, started)
        active = timers.list_timers()
        check("timer uses Clicker reminder scheduler",
              len(active) == 1 and active[0].get("kind") == "timer" and active[0].get("text") == "Tea", str(active))
        timer_list = tools.execute_tool("timer", {"action": "list"}, cfg)
        check("timer list shows time left", "Tea" in timer_list and "ends in" in timer_list, timer_list)
        canceled = tools.execute_tool("timer", {"action": "cancel", "id": active[0]["id"]}, cfg)
        check("timer cancel removes the timer", "Canceled timer" in canceled and len(timers.list_timers()) == 0, canceled)
        quick_timer = localcmd.try_local("set a timer for 2 minutes", {"allow_control": True, "allow_files": True})
        check("quick timer command works without an AI call",
              bool(quick_timer) and "2 minutes" in quick_timer and "is set for" in quick_timer, str(quick_timer))

        sample = ('<?xml version="1.0"?><rss version="2.0"><channel><title>News</title>'
                  '<item><title>Big AI news - Example News</title><link>https://example.com/ai</link>'
                  '<pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate></item>'
                  '<item><title>Second story - Other Source</title><link>https://example.com/two</link>'
                  '<pubDate>Sat, 19 Dec 2026 09:00:00 GMT</pubDate></item></channel></rss>')
        items = news.parse_rss(sample, limit=2)
        news_text = news.get_news("AI", fetch=lambda url: sample)
        check("news reads RSS headlines with sources and links",
              len(items) == 2 and items[0]["title"] == "Big AI news" and items[0]["source"] == "Example News"
              and "Latest news for AI" in news_text and "Example News" in news_text and "https://example.com/ai" in news_text,
              str((items, news_text))[:240])
        orig_get_news = news.get_news
        news.get_news = lambda topic="", category="", limit=6, fetch=None: "Latest news for %s: test headline." % (topic or "top stories")
        try:
            quick_news = localcmd.try_local("news artificial intelligence", {"allow_control": True})
        finally:
            news.get_news = orig_get_news
        check("quick news command works without an AI call",
              bool(quick_news) and "artificial intelligence" in quick_news and "test headline" in quick_news, str(quick_news))

        pressed = []
        opened = []
        next_out = media.control("next", key_press=pressed.append)
        song_out = media.control("play_music", "lofi beats", "youtube", opener=opened.append)
        check("media controls keys and opens music searches",
              pressed == ["nexttrack"] and "next track" in next_out.lower()
              and opened and "youtube.com/results?search_query=lofi%20beats" in opened[0] and "YouTube" in song_out,
              str((pressed, opened, next_out))[:240])
        orig_open = media.webbrowser.open
        quick_opened = []
        media.webbrowser.open = lambda url: quick_opened.append(url)
        try:
            quick_music = localcmd.try_local("play music lofi beats", {"allow_control": True})
        finally:
            media.webbrowser.open = orig_open
        check("quick music command opens a search without an AI call",
              bool(quick_music) and "YouTube" in quick_music and quick_opened
              and "lofi%20beats" in quick_opened[0], str((quick_music, quick_opened))[:200])

        def fake_search(query):
            return "1. Result for %s\n   https://example.com/a\n   snippet text" % query

        def fake_page(url):
            return "Page text for %s about Jarvis features and arc reactors." % url

        report = research.deep_research("Arc reactor", cfg, depth=1, search_fn=fake_search, page_fn=fake_page,
                                        save_dir=os.path.join(folder, "research"))
        report_path = ""
        if "Research report saved to " in report:
            report_path = report.split("Research report saved to ", 1)[1].splitlines()[0].strip()
        report_text = open(report_path, encoding="utf-8").read() if report_path and os.path.isfile(report_path) else ""
        check("deep research saves a cited Markdown report",
              bool(report_path) and os.path.isfile(report_path) and "https://example.com/a" in report_text
              and "Search results" in report_text and "Source 1" in report_text, report[:220])

        def fake_fetch(url, payload=None, timeout=15):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "qwen2.5:7b", "size": 4700000000, "modified_at": "2026-12-19"}]}
            if url.endswith("/api/ps"):
                return {"models": [{"name": "qwen2.5:7b"}]}
            if url.endswith("/api/pull"):
                return {"status": "success"}
            return {}

        info = localai.get_status({"base_url": "http://localhost:11434/v1"}, fetcher=fake_fetch)
        pulled = localai.pull_model("qwen2.5:7b", fetcher=fake_fetch)
        missing = localai.get_status({"base_url": "http://localhost:11434/v1"},
                                     fetcher=lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
        check("local AI status lists models and handles a stopped Ollama",
              info["ok"] and info["models"][0]["name"] == "qwen2.5:7b" and info["running"] == ["qwen2.5:7b"]
              and "Pull finished" in pulled and not missing["ok"] and "not reachable" in localai.format_status(missing),
              str((info, pulled, missing))[:220])

        server_path = os.path.join(folder, "fake_mcp.py")
        with open(server_path, "w", encoding="utf-8") as f:
            f.write("import sys, json\nfor line in sys.stdin:\n"
                    "    try: msg=json.loads(line)\n    except Exception: continue\n"
                    "    rid=msg.get('id'); method=msg.get('method')\n"
                    "    if method=='initialize':\n"
                    "        print(json.dumps({'jsonrpc':'2.0','id':rid,'result':{'protocolVersion':'2025-06-18','capabilities':{'tools':{}},'serverInfo':{'name':'fake','version':'1'}}}), flush=True)\n"
                    "    elif method=='tools/list':\n"
                    "        print(json.dumps({'jsonrpc':'2.0','id':rid,'result':{'tools':[{'name':'echo','description':'Echo text back','inputSchema':{'type':'object'}}]}}), flush=True)\n"
                    "    elif method=='tools/call':\n"
                    "        args=(msg.get('params') or {}).get('arguments') or {}\n"
                    "        print(json.dumps({'jsonrpc':'2.0','id':rid,'result':{'content':[{'type':'text','text':'echo: '+str(args.get('text',''))}]}}), flush=True)\n")
        added = mcp.add_server("fake", sys.executable, [server_path])
        servers_text = mcp.execute_mcp({"action": "list_servers"})
        tools_text = mcp.execute_mcp({"action": "tools", "server": "fake"})
        called = mcp.execute_mcp({"action": "call", "server": "fake", "tool": "echo", "params": {"text": "jarvis"}})
        removed = mcp.execute_mcp({"action": "remove_server", "name": "fake"})
        check("MCP client adds a server, lists tools and calls a tool",
              added["name"] == "fake" and "fake" in servers_text and "echo" in tools_text
              and called == "echo: jarvis" and "Removed" in removed, str((tools_text, called, removed))[:240])
        blocked = tools.execute_tool("mcp", {"action": "call", "server": "fake", "tool": "echo", "params": {"text": "x"}},
                                     {"allow_commands": False})
        check("MCP is blocked when commands are off", "turned off" in blocked, blocked)

        orig_avail = ai_mod.local_stt_available
        orig_local = ai_mod.transcribe_local
        ai_mod.local_stt_available = lambda cfg=None: True
        ai_mod.transcribe_local = lambda wav, cfg=None: "local words"
        try:
            heard = ai_mod.transcribe(b"wav", {"base_url": "http://localhost:11434/v1", "api_key": "", "model": "qwen"})
        finally:
            ai_mod.local_stt_available = orig_avail
            ai_mod.transcribe_local = orig_local
        check("offline Whisper fallback turns speech into text", heard == "local words", str(heard))
    finally:
        memory.reset_store()
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(folder, ignore_errors=True)


def test_skydive_heyclicky_freefall():
    import shutil
    from datetime import datetime, timedelta
    from clicker import agents, automation, config as config_mod, localcmd, mcp, memory, modes, notebook, prompt, suggestions, tools

    cfg = {"allow_files": True, "allow_control": True, "allow_commands": True}
    schemas = {t["function"]["name"] for t in tools.tool_schemas()}
    check("Skydive, HeyClicky and Freefall tools are available",
          all(name in schemas for name in ("computer_mode", "agents", "suggestions"))
          and config_mod.default_config().get("action_mode") == "drive"
          and config_mod.default_config().get("safety_gate") is True)
    from clicker import accounts as accounts_mod
    catalog_out = tools.execute_tool("accounts", {"action": "apps"}, cfg)
    check("accounts catalog has 100+ apps with labeled accounts",
          len(accounts_mod.SERVICE_URLS) >= 100 and "Connected app catalog" in catalog_out
          and "github" in catalog_out.lower(), str(len(accounts_mod.SERVICE_URLS)) + " " + catalog_out[:120])
    readme = open("README.md", encoding="utf-8").read()
    check("Skydive, HeyClicky and Freefall features are explained to the AI and in README",
          "46. Skydive, HeyClicky and Freefall action modes" in prompt.SYSTEM_PROMPT
          and "47. Named agents and proactive suggestions" in prompt.SYSTEM_PROMPT
          and all(s in readme for s in ("Skydive, HeyClicky and Freefall features", "Action modes (Freefall-style)",
                                         "Safety gate", "Esc twice to stop", "Named agents (HeyClicky Clickys style)",
                                         "Proactive suggestions (HeyClicky style)", "MCP client and server")))

    guide_cfg = dict(cfg, action_mode="guide")
    guide_out = tools.execute_tool("click", {"x": 100, "y": 100}, guide_cfg)
    check("Guide mode explains and blocks clicks",
          "Guide mode is on" in guide_out and "never clicks or types" in guide_out, guide_out)
    dry_cfg = dict(cfg, action_mode="dry_run")
    dry_out = tools.execute_tool("type_text", {"text": "hello"}, dry_cfg)
    check("Dry-run mode plans a step and does not act",
          "Dry-run mode is on" in dry_out and "Planned step: type_text" in dry_out, dry_out)
    bg_cfg = dict(cfg, action_mode="background")
    bg_block = tools.execute_tool("press_key", {"keys": "enter"}, bg_cfg)
    check("Background mode blocks real key presses and asks for Drive mode",
          "Background mode is on" in bg_block and "Drive mode" in bg_block, bg_block)
    orig_bg_click = automation.background_click
    orig_bg_type = automation.background_type_text
    bg_calls = []
    automation.background_click = lambda x, y: (bg_calls.append(("click", x, y)) or (True, "Background click pressed the control through Windows accessibility without moving the pointer."))
    automation.background_type_text = lambda text: (bg_calls.append(("type", text)) or (True, "Background mode put the text into the focused field through Windows accessibility without moving the pointer."))
    try:
        bg_click = tools.execute_tool("click", {"x": 100, "y": 200}, bg_cfg)
        bg_type = tools.execute_tool("type_text", {"text": "background words"}, bg_cfg)
    finally:
        automation.background_click = orig_bg_click
        automation.background_type_text = orig_bg_type
    check("Background mode sends clicks and text without moving the pointer",
          "without moving the pointer" in bg_click and "without moving the pointer" in bg_type
          and bg_calls and bg_calls[0][0] == "click" and bg_calls[1] == ("type", "background words"), str((bg_click, bg_type))[:220])
    bg_src = open("clicker/automation.py", encoding="utf-8").read()
    check("Background mode finds WinUI and legacy dialog controls and types through native controls",
          all(s in bg_src for s in ("Add-Type -AssemblyName WindowsBase", "WindowFromPoint", "GetGUIThreadInfo",
                                      "PostMessage($ah, 0x00F5", "0x0102", "0x00B1", "ControlViewWalker")))
    orig_run_ps = automation._run_powershell
    ps_scripts = []
    def fake_ps(script, timeout=10, extra_env=None):
        ps_scripts.append(script)
        return 0, "OK invoke", ""
    automation._run_powershell = fake_ps
    try:
        ok_click, msg_click = automation.background_click(10, 20)
        ok_type, msg_type = automation.background_type_text("hello")
    finally:
        automation._run_powershell = orig_run_ps
    check("Background click and text keep the pointer still and report accessibility actions",
          ok_click and "invoke" in msg_click and ok_type and "without moving the pointer" in msg_type
          and any("GetGUIThreadInfo" in s for s in ps_scripts) and all("WindowsBase" in s for s in ps_scripts),
          str((msg_click, msg_type))[:200])

    safe_cfg = dict(cfg, safety_gate=True, action_mode="drive")
    hooks = DummyHooks()
    hooks.allow = False
    orig_type = automation.type_text
    typed = []
    automation.type_text = lambda text: typed.append(text)
    try:
        blocked_text = tools.execute_tool("type_text", {"text": "my password is hunter2"}, safe_cfg, hooks)
        hooks.allow = True
        allowed_text = tools.execute_tool("type_text", {"text": "my password is hunter2"}, safe_cfg, hooks)
    finally:
        automation.type_text = orig_type
    check("Safety gate asks before typing credentials",
          "Stopped" in blocked_text and "Typed" in allowed_text and typed == ["my password is hunter2"]
          and any("passwords" in ask for ask in hooks.asks), str((blocked_text, allowed_text, hooks.asks))[:240])
    tracker = modes.EscTracker(1.0)
    check("Esc twice within one second is detected as stop",
          tracker.hit(10.0) is False and tracker.hit(10.6) is True and tracker.hit(20.0) is False)
    check("App watches for Esc twice and stops a running task",
          "_start_esc_watcher" in open("clicker/app.py", encoding="utf-8").read()
          and "GetAsyncKeyState" in open("clicker/app.py", encoding="utf-8").read())
    mode_out = tools.execute_tool("computer_mode", {"action": "get"}, cfg)
    speed_out = tools.execute_tool("computer_mode", {"action": "set", "mode": "guide"}, cfg)
    check("computer_mode tool reports and switches mode",
          "Balanced" in mode_out and cfg.get("action_mode") == "guide" and "Guide" in speed_out, str((mode_out, speed_out))[:220])

    folder = tempfile.mkdtemp(prefix="clicker_sky_")
    env_keys = ("CLICKER_CONFIG", "CLICKER_AGENTS", "CLICKER_AGENTS_DIR", "CLICKER_SUGGESTIONS",
                "CLICKER_NOTEBOOK", "CLICKER_MEMORY", "CLICKER_MCP")
    old_env = {key: os.environ.get(key) for key in env_keys}
    for key in env_keys:
        os.environ[key] = os.path.join(folder, key.lower() + ".json")
    os.environ["CLICKER_AGENTS_DIR"] = os.path.join(folder, "Agents")
    memory.reset_store()
    try:
        quick_cfg = {"allow_control": True, "allow_files": True, "allow_commands": True}
        guide_quick = localcmd.try_local("guide mode", quick_cfg)
        mode_after_guide = quick_cfg.get("action_mode")
        drive_quick = localcmd.try_local("drive mode", quick_cfg)
        speed_quick = localcmd.try_local("action speed fast", quick_cfg)
        check("Quick mode and speed commands work without an AI call",
              bool(guide_quick) and "Guide" in guide_quick and mode_after_guide == "guide"
              and bool(drive_quick) and quick_cfg.get("action_mode") == "drive"
              and bool(speed_quick) and quick_cfg.get("action_speed") == "fast",
              str((guide_quick, drive_quick, speed_quick))[:220])
        pressed = []
        orig_press = automation.press_key
        automation.press_key = lambda combo, hold=0.0: pressed.append(combo)
        try:
            tab_out = localcmd.try_local("next tab", {"allow_control": True})
            zoom_out = localcmd.try_local("zoom in", {"allow_control": True})
        finally:
            automation.press_key = orig_press
        check("Quick tab and zoom commands work without an AI call",
              bool(tab_out) and bool(zoom_out) and pressed == ["ctrl+tab", "ctrl+="], str((tab_out, zoom_out, pressed))[:200])

        agent_cfg = {"base_dir": os.path.join(folder, "base")}
        created = tools.execute_tool("agents", {"action": "create", "name": "Research Agent", "role": "Researcher",
                                                "instructions": "Give short sourced answers.", "color": "blue"}, agent_cfg)
        remembered = tools.execute_tool("agents", {"action": "remember", "name": "Research", "text": "Prefers short reports."}, agent_cfg)
        recalled = tools.execute_tool("agents", {"action": "recall", "name": "Research", "query": "short"}, agent_cfg)
        logged = tools.execute_tool("agents", {"action": "log", "name": "Research", "question": "Hi", "answer": "Hello"}, agent_cfg)
        wrote = tools.execute_tool("agents", {"action": "write_file", "name": "Research", "filename": "plan.md", "content": "# Plan"}, agent_cfg)
        listed = tools.execute_tool("agents", {"action": "list"}, agent_cfg)
        files = tools.execute_tool("agents", {"action": "files", "name": "Research"}, agent_cfg)
        got = tools.execute_tool("agents", {"action": "get", "name": "Research"}, agent_cfg)
        agent_obj = agents.get_agent("Research")
        readme_path = os.path.join(agent_obj["folder"], "README.md") if agent_obj else ""
        check("Named agents keep instructions, memory, history and files",
              "Created agent Research Agent" in created and "Saved to Research Agent's memory" in remembered
              and "Prefers short reports" in recalled and "Saved chat" in logged and "plan.md" in wrote
              and "Research Agent" in listed and "plan.md" in files and "Short sourced" not in got
              and "Give short sourced answers" in got and "Prefers short reports" in got
              and os.path.isfile(readme_path) and os.path.isfile(os.path.join(agent_obj["folder"], "plan.md")),
              str((created, recalled, files, got))[:260])
        deleted_agent = tools.execute_tool("agents", {"action": "delete", "name": "Research"}, agent_cfg)
        check("Named agents can be deleted while files stay", "Deleted agent" in deleted_agent and agents.list_agents() == [], deleted_agent)

        store = memory.get_store()
        now = datetime.now()
        notebook.add_event("Team meeting", (now + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"), location="Room 4")
        store.add_reminder("Call the bank", (now + timedelta(minutes=25)).isoformat())
        notebook.add_missed_call("555-0100", "Alice")
        sug_list = tools.execute_tool("suggestions", {"action": "list"}, agent_cfg)
        items = suggestions.generate()
        first = items[0] if items else {}
        adjusted = tools.execute_tool("suggestions", {"action": "adjust", "id": first.get("id", ""), "change": "Keep it short"}, agent_cfg)
        dismissed = tools.execute_tool("suggestions", {"action": "dismiss", "id": first.get("id", "")}, agent_cfg)
        after_dismiss = tools.execute_tool("suggestions", {"action": "list"}, agent_cfg)
        fake_app_calls = []
        class FakeApp:
            def post(self, fn):
                fn()
            def start_task(self, prompt):
                fake_app_calls.append(prompt)
        hooks2 = DummyHooks()
        hooks2.app = FakeApp()
        remaining = suggestions.generate()
        target = remaining[0] if remaining else {}
        accepted = tools.execute_tool("suggestions", {"action": "do", "id": target.get("id", "")}, agent_cfg, hooks2)
        quick_sug = localcmd.try_local("suggestions", {"allow_control": True})
        check("Proactive suggestions use schedule, reminders and missed calls",
              "Plan my day" in sug_list and "Call the bank" in sug_list and "Team meeting" in sug_list
              and "Alice" in sug_list and "Adjusted suggestion" in adjusted and "Dismissed suggestion" in dismissed
              and first.get("title", "zzz") not in after_dismiss and "Started suggestion" in accepted
              and fake_app_calls and bool(quick_sug) and "Suggestions" in quick_sug,
              str((sug_list, adjusted, dismissed, accepted, fake_app_calls))[:280])

        mcp.add_server("clicker_self", sys.executable, ["-m", "clicker.mcp_server"],
                       env={"PYTHONPATH": os.getcwd(), "CLICKER_CONFIG": os.environ["CLICKER_CONFIG"]})
        server_tools = mcp.execute_mcp({"action": "tools", "server": "clicker_self"})
        server_call = mcp.execute_mcp({"action": "call", "server": "clicker_self", "tool": "system_info", "params": {}})
        server_removed = mcp.execute_mcp({"action": "remove_server", "name": "clicker_self"})
        check("Clicker runs as an MCP server for other agents",
              "system_info" in server_tools and ("Local time" in server_call or "Computer:" in server_call)
              and "Removed" in server_removed,
              str((server_tools[:120], server_call[:180], server_removed))[:260])
    finally:
        memory.reset_store()
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(folder, ignore_errors=True)


def test_jarvis_screen_and_controls():
    import shutil
    from clicker import phone as phone_mod

    app_src = open("clicker/app.py", encoding="utf-8").read()
    panel_src = open("clicker/panel.py", encoding="utf-8").read()
    jarvis_src = open("clicker/jarvis.py", encoding="utf-8").read()
    tray_src = open("clicker/tray.py", encoding="utf-8").read()
    manifest = open("android/AndroidManifest.xml", encoding="utf-8").read()
    java = open(os.path.join("android", "java", "com", "clicker", "app", "MainActivity.java"), encoding="utf-8").read()
    check("Settings has action mode, action speed and safety gate controls", all(s in app_src for s in (
        "self.action_mode_var", "self.action_speed_var", "self.safety_gate_var",
        '"action_mode": self.mode_labels', '"action_speed": self.speed_labels',
        '"safety_gate": bool(self.safety_gate_var.get())', "Ask before risky actions",
        '"Action mode"', '"Action speed"', '"Safety gate"')))
    check("Jarvis quick settings have action mode, action speed and safety gate controls", all(s in jarvis_src for s in (
        "self.q_mode_var", "self.q_speed_var", "self.q_safety_var", '"Action mode"', '"Action speed"',
        '"Safety gate: ask before risky actions', '"action_mode": self.mode_labels.get(self.q_mode_var.get()',
        '"action_speed": self.speed_labels.get(self.q_speed_var.get()', '"safety_gate": bool(self.q_safety_var.get())',
        "self._load_settings_vars()")))
    check("PC panel Home shows named agents and suggestions with buttons", all(s in panel_src for s in (
        "self.home_agents_list", "self.home_suggestions_list", 'self._small_btn(arow_home, "New agent"',
        'self._small_btn(srow_home, "Do it"', 'self._small_btn(srow_home, "Adjust"',
        'self._small_btn(srow_home, "Dismiss"', "def ask_agent_click(self, item=None)",
        "def do_suggestion(self, item=None)")))
    check("Jarvis has its own PC screen with talk view and controls", all(s in jarvis_src for s in (
        "class JarvisWindow", "def add_user", "def show_reply", "def show_error", "def send", "def talk",
        "def stop", "def apply_theme", "def _load_history", '"J A R V I S"', "Agents", "Suggestions"))
          and all(s in app_src for s in ("from .jarvis import JarvisWindow", "self.jarvis_win = None",
                                           "def open_jarvis", "def jarvis_ask", "JarvisWindow(self)",
                                           "self.jarvis_win.show_reply", "self.jarvis_win.show_error"))
          and "Open Jarvis screen" in tray_src)
    check("PC panel has Agents and Suggestions tabs with buttons", all(s in panel_src for s in (
        '"Agents", "Suggestions"', "self.agents_page", "self.suggestions_page", "def new_agent_click",
        "def ask_agent_click", "def remember_agent_click", "def do_suggestion", "def adjust_suggestion",
        "def dismiss_suggestion", "def reset_suggestions", '"New agent"', '"Do it"')))
    check("phone Jarvis screen has chat, talk, settings, agents and suggestions", all(s in phone_mod.PHONE_PAGE for s in (
        'id="jarvisScreen"', 'id="jsOrb"', 'id="jsInput"', 'id="jsTalkBtn"', 'id="jsSettingsBtn"',
        'id="jsAgentsBtn"', 'id="jsSuggestBtn"', 'id="jaSettingsPanel"', 'id="jaAgentsPanel"',
        'id="jsSuggestPanel"', '/api/jarvis/settings', '/api/jarvis/agents', '/api/jarvis/suggestions',
        "function openJarvis", "function renderJarvisAgents", "function renderJarvisSuggestions")))
    check("phone Jarvis screen is animated, multi-line and supports talk-over barge-in",
          all(s in phone_mod.PHONE_PAGE for s in (
              '<canvas id="jsOrb"', '<textarea id="jsInput"', 'function drawJarvisOn', 'function jarvisReply',
              'function startBarge', 'function jarvisInterrupt', 'Android.listenLive', 'function startLiveListen',
              'Shift+Enter', 'setTimeout(function(){ if($(\'jarvisScreen\').hidden) openJarvis(); }, 200)'))
          and 'Android.stopSpeak(); Android.speak' not in phone_mod.PHONE_PAGE)
    check("phone Jarvis can place real calls and save my number",
          all(s in phone_mod.PHONE_PAGE for s in ("action === 'call'", 'Android.callNumber(target)', 'id="pcMyNumber"', 'id="pcSaveNumber"'))
          and all(s in java for s in ('public void listenLive()', 'public void stopLiveListen()',
                                      'public String callNumber(final String rawTarget)', 'ACTION_CALL',
                                      'CONTACTS', 'getMyNumber()', 'setMyNumber('))
          and "CALL_PHONE" in manifest and "READ_CONTACTS" in manifest)
    standalone_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "android", "assets", "standalone.html"), encoding="utf-8").read()
    check("standalone Android app has animated Jarvis screen and call action", all(s in standalone_src for s in (
        'id="jarvisScreen"', 'id="jarvisCanvas"', 'id="jsInput"', 'function drawJarvis', 'function startBarge',
        'function jarvisSpeakReply', 'A.callNumber', 'id="myNumber"', 'id="saveMyNumber"',
        'window.clickerLivePartial', 'clickerSpokeDone')))
    check("PC Jarvis screen uses a multi-line box and interrupts on talk or type",
          all(s in jarvis_src for s in ('tk.Text', 'Shift-Return', 'def _listen_after_interrupt', 'cancel_running()', 'Interrupt'))
          and "def jarvis_ask" in app_src and "_jarvis_retry" in app_src)

    folder = tempfile.mkdtemp(prefix="clicker_jarvis_ui_")
    keys = ("CLICKER_AGENTS", "CLICKER_AGENTS_DIR", "CLICKER_SUGGESTIONS", "CLICKER_CONFIG")
    old_env = {k: os.environ.get(k) for k in keys}
    os.environ["CLICKER_AGENTS"] = os.path.join(folder, "agents.json")
    os.environ["CLICKER_AGENTS_DIR"] = os.path.join(folder, "Agents")
    os.environ["CLICKER_SUGGESTIONS"] = os.path.join(folder, "suggestions.json")
    os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")

    class Stub:
        def __init__(self):
            self.cfg = {"action_mode": "drive", "action_speed": "balanced", "safety_gate": True,
                        "allow_files": True, "allow_control": True, "allow_commands": True}
            self.busy = False
            self.started = []
            self.asks = []

        def post(self, fn):
            fn()

        def start_task(self, prompt, prompt_bar=True):
            self.started.append(prompt)

        def remote_ask(self, text, speaker=None):
            self.asks.append(text)
            return "Hello from Nova."

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sport = sock.getsockname()[1]
    sock.close()
    stub = Stub()
    ph = phone_mod.PhoneServer(stub, port=sport, code="JARV1", bind="127.0.0.1", https_port=0)
    ph.start()
    try:
        base = "http://127.0.0.1:%d" % sport

        def get_json(path):
            return json.loads(urllib.request.urlopen(base + path + "?code=JARV1", timeout=10).read().decode("utf-8"))

        def post_json(path, payload):
            data = dict(payload, code="JARV1")
            req = urllib.request.Request(base + path, data=json.dumps(data).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                return json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                return json.loads(exc.read().decode("utf-8", "replace"))

        initial = get_json("/api/jarvis")
        check("phone loads Jarvis settings, agents and suggestions", initial.get("ok") and initial.get("settings", {}).get("action_mode") == "drive"
              and any(s.get("title") == "Plan my day" for s in initial.get("suggestions", [])), str(initial)[:220])
        saved = post_json("/api/jarvis/settings", {"action_mode": "guide", "action_speed": "fast", "safety_gate": False})
        check("phone saves action mode, action speed and safety gate", saved.get("ok") and stub.cfg.get("action_mode") == "guide"
              and stub.cfg.get("action_speed") == "fast" and stub.cfg.get("safety_gate") is False, str(saved))
        bad = post_json("/api/jarvis/settings", {"action_speed": "warp"})
        check("phone rejects a bad action speed", not bad.get("ok") and "deliberate" in bad.get("error", "").lower(), str(bad))
        made = post_json("/api/jarvis/agents", {"action": "create", "name": "Nova", "role": "Planner", "instructions": "Keep plans short."})
        listed = get_json("/api/jarvis")
        remembered = post_json("/api/jarvis/agents", {"action": "remember", "name": "Nova", "text": "Likes simple plans."})
        asked = post_json("/api/jarvis/agents", {"action": "ask", "name": "Nova", "text": "Say hello."})
        removed = post_json("/api/jarvis/agents", {"action": "delete", "name": "Nova"})
        after = get_json("/api/jarvis")
        check("phone can create, remember, ask and delete a named agent", made.get("ok") and remembered.get("ok")
              and any(a.get("name") == "Nova" and a.get("role") == "Planner" for a in listed.get("agents", []))
              and asked.get("ok") and asked.get("reply") == "Hello from Nova."
              and stub.asks and "named agent Nova" in stub.asks[0]
              and removed.get("ok") and not after.get("agents"), str((made, listed, asked, removed))[:240])
        sug = get_json("/api/jarvis").get("suggestions", [])
        first = sug[0] if sug else {}
        second = sug[1] if len(sug) > 1 else first
        adjusted = post_json("/api/jarvis/suggestions", {"action": "adjust", "id": first.get("id", ""), "change": "Keep it short"})
        done = post_json("/api/jarvis/suggestions", {"action": "do", "id": first.get("id", "")})
        dismissed = post_json("/api/jarvis/suggestions", {"action": "dismiss", "id": second.get("id", "")})
        check("phone can adjust, start and dismiss suggestions", adjusted.get("ok") and "Adjusted" in adjusted.get("message", "")
              and done.get("ok") and "Started suggestion" in done.get("message", "")
              and stub.started and "Change: Keep it short" in stub.started[0]
              and dismissed.get("ok") and "Dismissed" in dismissed.get("message", ""),
              str((adjusted, done, dismissed, stub.started))[:260])
    finally:
        ph.stop()
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(folder, ignore_errors=True)


def test_realtime_voice_mode():
    import time
    from types import SimpleNamespace
    from clicker import app as app_mod, config as config_mod, realtime as rt_mod

    check("real-time voice recognizes stop and cancel words",
          rt_mod.is_stop_command("Stop.") and rt_mod.is_stop_command("Stop clicker")
          and rt_mod.is_stop_command("clicker stop now") and rt_mod.is_stop_command("cancel")
          and rt_mod.is_stop_command("wait")
          and not rt_mod.is_stop_command("stop music") and not rt_mod.is_stop_command("open notepad"))
    check("real-time voice finds clear early action words",
          rt_mod.is_actionable_partial("open notepad") and rt_mod.is_actionable_partial("please click Start")
          and rt_mod.is_actionable_partial("scroll down") and rt_mod.is_actionable_partial("type hello")
          and not rt_mod.is_actionable_partial("open the") and not rt_mod.is_actionable_partial("open")
          and not rt_mod.is_actionable_partial("what is the weather"))
    tracker = rt_mod.PartialCommandTracker()
    first = tracker.consider_partial("open notepad")
    second = tracker.consider_partial("open notepad")
    follow = tracker.finish("open notepad and type hello")
    check("real-time tracker starts an early action once and sends the rest as a follow-up",
          first[0] == "ignore" and second == ("early", "open notepad")
          and follow == ("continue", "type hello") and tracker.finish("open notepad")[0] == "ignore",
          str((first, second, follow)))
    stop_tracker = rt_mod.PartialCommandTracker()
    check("real-time tracker stops at once on a stop partial without repeating it",
          stop_tracker.consider_partial("stop")[0] == "stop" and stop_tracker.finish("stop")[0] == "ignore")
    check("real-time echo filter ignores Jarvis speaker words",
          rt_mod.looks_like_echo("give me my daily briefing", "Give me my daily briefing. Weather, plans and workflows.")
          and not rt_mod.looks_like_echo("open notepad", "Give me my daily briefing. Weather, plans and workflows."))

    app_src = open("clicker/app.py", encoding="utf-8").read()
    readme = open("README.md", encoding="utf-8").read()
    prompt_src = open("clicker/prompt.py", encoding="utf-8").read()
    jarvis_src = open("clicker/jarvis.py", encoding="utf-8").read()
    cfg_default = config_mod.default_config()
    check("real-time voice uses existing voice and screen tools with stop and talk-over",
          cfg_default.get("realtime_voice") is False
          and all(s in app_src for s in ("set_realtime_voice", "_realtime_command", "_realtime_stop",
                                          "_next_realtime", "ai.transcribe(wav, dict(self.cfg))",
                                          "self.speaker.stop()", "self.cancel_running()", "self.submit(text)",
                                          "realtime_var", '"realtime_voice": bool(self.realtime_var.get())',
                                          "Real-time voice mode (talk over Jarvis, say stop to stop)"))
          and "48. Real-time voice mode" in prompt_src
          and "Real-time voice mode (Skydive and Freefall style)" in readme
          and "toggle_live_voice" in jarvis_src and "Live voice" in jarvis_src)
    paused = SimpleNamespace(cfg={"wake_word": True}, busy=False, bar=SimpleNamespace(recording=False, visible=False),
                             realtime_running=lambda: True, settings_win=None, tutorial_step=None,
                             speaker=SimpleNamespace(is_active=lambda: False))
    check("wake listener pauses while real-time voice mode is on",
          app_mod.ClickerApp._wake_paused(paused) is True)

    class FakeVoiceApp:
        def __init__(self):
            self.busy = False
            self.closed_by_user = False
            self._realtime_queue = []
            self.submitted = []
            self.cancelled = 0
            self.stopped_speech = 0
            self.pet_state = ""
            self.livebar = SimpleNamespace(show=lambda t: None, hide=lambda: None)
            self.bar = SimpleNamespace(visible=False, hands_free=False, stop_hands_free=lambda: None,
                                       set_status=lambda t: None)
            self.speaker = SimpleNamespace(stop=self._stop_speech)
            self.jarvis_win = None
            self.root = SimpleNamespace(after=lambda ms, fn: None)

        def _stop_speech(self):
            self.stopped_speech += 1

        def realtime_running(self):
            return True

        def submit(self, text):
            self.submitted.append(text)

        def cancel_running(self):
            self.cancelled += 1
            self.busy = False

        def set_pet(self, state):
            self.pet_state = state

        _handle_realtime_phrase = app_mod.ClickerApp._handle_realtime_phrase

    fake = FakeVoiceApp()
    app_mod.ClickerApp._realtime_command(fake, "open notepad", early=True, continuation=False)
    check("early clear action starts before the user finishes speaking", fake.submitted == ["open notepad"])
    fake.busy = True
    fake.submitted.clear()
    app_mod.ClickerApp._realtime_command(fake, "type hello", early=False, continuation=True)
    check("rest of sentence queues while the first action runs",
          fake._realtime_queue == ["type hello"] and fake.submitted == [])
    fake.busy = False
    app_mod.ClickerApp._next_realtime(fake)
    check("queued rest runs after the first action", fake.submitted == ["type hello"] and not fake._realtime_queue)
    fake.busy = True
    fake.submitted.clear()
    fake._realtime_queue = []
    app_mod.ClickerApp._realtime_command(fake, "open calculator", early=False, continuation=False)
    check("new talk-over command cancels the old task and queues the new one",
          fake.cancelled == 1 and fake._realtime_queue == ["open calculator"] and fake.submitted == [])
    fake._realtime_queue = []
    fake.cancelled = 0
    fake.stopped_speech = 0
    fake.busy = True
    app_mod.ClickerApp._realtime_stop(fake, "stop")
    check("saying stop stops speech and the running task",
          fake.stopped_speech == 1 and fake.cancelled == 1 and fake.busy is False)
    off = []
    fake.set_realtime_voice = lambda enabled, **kw: off.append(enabled)
    handled = app_mod.ClickerApp._handle_realtime_phrase(fake, "voice mode off")
    check("voice mode off phrase turns real-time voice off", handled and off == [False])

    try:
        import numpy as np
    except Exception:
        np = None
    if np is not None:
        loud = np.full((1600, 1), 2000, dtype=np.int16)
        quiet = np.zeros((1600, 1), dtype=np.int16)
        stop_events = []
        rt_stop = rt_mod.RealtimeVoiceMode(
            transcribe=lambda wav: "stop",
            on_command=lambda t, early=False, continuation=False: stop_events.append(("cmd", t)),
            on_stop=lambda t="": stop_events.append(("stop", t)),
            partial_start=0.0, partial_every=0.01, silence_end=0.4, min_speech=0.2, block_duration=0.1)
        now = 0.0
        for _ in range(5):
            rt_stop.feed_block(loud, now=now)
            now += 0.1
            time.sleep(0.04)
        deadline = time.time() + 2.0
        while not stop_events and time.time() < deadline:
            time.sleep(0.02)
        check("saying stop stops during speech from a partial transcript",
              any(e[0] == "stop" for e in stop_events), str(stop_events))

        early_events = []
        spoken = {"text": "open notepad"}
        rt_early = rt_mod.RealtimeVoiceMode(
            transcribe=lambda wav: spoken["text"],
            on_command=lambda t, early=False, continuation=False: early_events.append((t, early, continuation)),
            on_stop=lambda t="": early_events.append(("STOP", t, False)),
            partial_start=0.0, partial_every=0.01, silence_end=0.4, min_speech=0.2, block_duration=0.1)
        now = 0.0
        for _ in range(5):
            rt_early.feed_block(loud, now=now)
            now += 0.1
            time.sleep(0.05)
        deadline = time.time() + 2.0
        while not early_events and time.time() < deadline:
            time.sleep(0.02)
        check("early action starts while the user is still speaking",
              ("open notepad", True, False) in early_events, str(early_events))
        spoken["text"] = "open notepad and type hello"
        for _ in range(8):
            rt_early.feed_block(quiet, now=now)
            now += 0.1
            time.sleep(0.02)
        deadline = time.time() + 2.0
        while ("type hello", False, True) not in early_events and time.time() < deadline:
            time.sleep(0.02)
        check("final words queue the rest after an early start without repeating the command",
              ("type hello", False, True) in early_events
              and not any(e[1] is False and e[2] is False for e in early_events),
              str(early_events))


def test_chrome_extension():
    import inspect
    import zipfile
    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import bridge as bridge_mod
    from clicker import tools as tools_mod

    ext_dir = os.path.join(ROOT, "chrome_extension")
    manifest_path = os.path.join(ext_dir, "manifest.json")
    check("chrome extension manifest exists", os.path.isfile(manifest_path))
    manifest = json.load(open(manifest_path, "r", encoding="utf-8"))
    perms = manifest.get("permissions") or []
    hosts = manifest.get("host_permissions") or []
    check("chrome extension manifest is MV3", manifest.get("manifest_version") == 3
          and manifest.get("name") == "Clicker for Chrome" and manifest.get("version") == "1.0.0")
    check("chrome extension manifest permissions", "scripting" in perms and "tabs" in perms and "alarms" in perms
          and "<all_urls>" in hosts and "http://127.0.0.1/*" in hosts, str(perms) + str(hosts))
    check("chrome extension manifest entry points", manifest.get("background", {}).get("service_worker") == "background.js"
          and manifest.get("action", {}).get("default_popup") == "popup.html")
    bg_text = open(os.path.join(ext_dir, "background.js"), "r", encoding="utf-8").read()
    popup_text = open(os.path.join(ext_dir, "popup.js"), "r", encoding="utf-8").read()
    page_text = open(os.path.join(ext_dir, "popup.html"), "r", encoding="utf-8").read()
    for action_name in ("get_page", "list_tabs", "open_url", "switch_tab", "close_tab", "back", "forward", "reload",
                        "click", "fill", "press_key", "scroll", "find", "select_text"):
        check("chrome extension handles " + action_name, ('"%s"' % action_name) in bg_text)
    check("chrome extension uses local bridge only", "http://127.0.0.1:32123" in bg_text and "http://127.0.0.1:32123" in popup_text
          and "chrome.scripting.executeScript" in bg_text and "/extension/next" in bg_text and "/extension/result" in bg_text)
    check("chrome extension has no remote script or eval", "eval(" not in bg_text and "eval(" not in popup_text
          and "http://" not in bg_text.replace("http://127.0.0.1:32123", "")
          and "http://" not in popup_text.replace("http://127.0.0.1:32123", ""))
    check("chrome popup has send and ask controls", "Send tab to Clicker" in page_text and "Send selected text" in page_text
          and "Ask Clicker" in page_text and "/extension/send" in popup_text and "Open panel" in page_text
          and "<script src=\"popup.js\"></script>" in page_text)
    for size in ("16", "48", "128"):
        icon_path = os.path.join(ext_dir, "icons", "icon%s.png" % size)
        check("chrome extension icon " + size, os.path.isfile(icon_path) and os.path.getsize(icon_path) > 80)
    check("chrome extension README", os.path.isfile(os.path.join(ext_dir, "README.md"))
          and "Load unpacked" in open(os.path.join(ext_dir, "README.md"), "r", encoding="utf-8").read())

    zip_path = os.path.join(ROOT, "downloads", "ClickerChromeExtension.zip")
    check("chrome extension zip exists", os.path.isfile(zip_path))
    if os.path.isfile(zip_path):
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            check("chrome extension zip has files", {"manifest.json", "background.js", "popup.html", "popup.js",
                  "README.md", "icons/icon16.png", "icons/icon48.png", "icons/icon128.png"}.issubset(names), str(sorted(names))[:200])
            check("chrome extension zip matches folder", zf.read("manifest.json") == open(manifest_path, "rb").read()
                  and zf.read("background.js") == open(os.path.join(ext_dir, "background.js"), "rb").read())

    check("app has receive_extension_context", callable(getattr(app_mod.ClickerApp, "receive_extension_context", None)))
    schema = next((t.get("function", {}) for t in tools_mod.tool_schemas() if t.get("function", {}).get("name") == "browser"), {})
    check("browser tool schema exists", "Chrome" in schema.get("description", "")
          and "select_text" in schema.get("parameters", {}).get("properties", {}).get("action", {}).get("enum", []))
    check("prompt has browser rule", "49. Chrome browser extension" in prompt.SYSTEM_PROMPT
          and "browser" in prompt.SYSTEM_PROMPT and "Load unpacked" in prompt.SYSTEM_PROMPT)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    class ExtStubApp:
        def __init__(self):
            self.cfg = {"bridge_port": port}
            self.calls = []
            self.asked = []
            self.contexts = []

        def post(self, fn):
            self.calls.append(fn)

        def request_from_bridge(self, text):
            self.asked.append(text)

        def receive_extension_context(self, context):
            self.contexts.append(context)

    stub = ExtStubApp()
    local = bridge_mod.LocalBridge(stub)
    local.start()
    base = "http://127.0.0.1:%d" % port
    hooks = SimpleNamespace(app=SimpleNamespace(bridge=local, cfg=stub.cfg))

    def run_calls():
        for fn in stub.calls:
            fn()
        stub.calls.clear()

    def post_json(path, payload):
        req = urllib.request.Request(base + path, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "text/plain;charset=UTF-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())

    try:
        if local.server is None:
            check("extension bridge started", False, "port busy")
        out = tools_mod.execute_tool("browser", {"action": "status"}, stub.cfg, hooks)
        check("browser status offline explains install", "not connected" in out and "Load unpacked" in out, out)
        out = tools_mod.execute_tool("browser", {"action": "click", "text": "Buy"}, stub.cfg, hooks)
        check("browser offline command refuses", "not connected" in out and not stub.calls, out)
        reply = post_json("/extension/send", {"action": "tab", "tab": {"tabId": 7, "title": "Example page", "url": "https://example.com/a",
                                                 "text": "Hello page text about apples and pears.", "selection": ""}})
        run_calls()
        check("extension send tab accepted", reply.get("ok") is True and len(stub.contexts) == 1
              and stub.contexts[0].get("title") == "Example page" and stub.contexts[0].get("text", "").startswith("Hello"))
        check("bridge stores latest tab context", local.latest_context.get("url") == "https://example.com/a"
              and local.extension_status().get("connected") is True)
        out = tools_mod.execute_tool("browser", {"action": "status"}, stub.cfg, hooks)
        check("browser status reports connected", "connected" in out and "Example page" in out, out)
        reply = post_json("/extension/send", {"action": "ask", "prompt": "What is this page about?",
                                             "tab": {"title": "Example page", "url": "https://example.com/a", "text": "Page body", "selection": "Selected words"}})
        run_calls()
        check("extension ask sends prompt and context", reply.get("ok") is True and stub.asked
              and "What is this page about?" in stub.asked[-1] and "Selected words" in stub.asked[-1]
              and "Example page" in stub.asked[-1], str(stub.asked[-1:])[:200])
        # Simulated extension: GET /extension/next, then POST /extension/result for two commands.
        received = []

        def fake_extension():
            for _ in range(2):
                deadline = time.time() + 5
                command = None
                while time.time() < deadline and command is None:
                    with urllib.request.urlopen(base + "/extension/next", timeout=5) as resp:
                        command = json.loads(resp.read().decode()).get("command")
                    if command is None:
                        time.sleep(0.05)
                received.append(command)
                if command and command.get("action") == "get_page":
                    post_json("/extension/result", {"id": command["id"], "ok": True, "result": {"title": "Live tab", "url": "https://live.example/",
                                "text": "Live page words", "selection": "picked text", "tabId": 12}})
                elif command:
                    post_json("/extension/result", {"id": command["id"], "ok": True, "result": {"message": "Clicked button: Save"}})

        worker = threading.Thread(target=fake_extension, daemon=True)
        worker.start()
        out = tools_mod.execute_tool("browser", {"action": "read_page"}, stub.cfg, hooks)
        check("browser read_page gets live tab", "Live tab" in out and "Live page words" in out and "https://live.example/" in out, out[:200])
        check("extension get_page command format", received and received[0] and received[0].get("action") == "get_page"
              and received[0].get("id"))
        check("bridge updates context from get_page", local.latest_context.get("title") == "Live tab")
        out = tools_mod.execute_tool("browser", {"action": "click", "text": "Save"}, stub.cfg, hooks)
        worker.join(timeout=6)
        check("browser click command reaches extension", len(received) > 1 and received[1] and received[1].get("action") == "click"
              and received[1].get("params", {}).get("text") == "Save", str(received[-1:]))
        check("browser click returns extension message", out == "Clicked button: Save", out)
        with local.lock:
            local.last_seen = 0.0
        out = tools_mod.execute_tool("browser", {"action": "selection"}, stub.cfg, hooks)
        check("browser selection offline fallback uses saved context", "picked text" in out, out)
        with local.lock:
            local.last_seen = 0.0
        out = tools_mod.execute_tool("browser", {"action": "play_game"}, stub.cfg, hooks)
        check("browser unknown action is rejected", "not connected" in out or "Unknown browser action" in out, out)
        with local.lock:
            local.last_seen = time.time()
        out = tools_mod.execute_tool("browser", {"action": "play_game"}, stub.cfg, hooks)
        check("browser unknown action message", "Unknown browser action" in out, out)
        with local.lock:
            local.last_seen = time.time()
        res = local.browser_command("get_page", {}, timeout=1)
        check("browser command timeout is clear", res.get("ok") is False and "did not answer" in res.get("error", ""), str(res))
    finally:
        local.stop()


def test_jarvis_pc_mini_and_speed():
    import shutil
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from clicker import ai as ai_mod, config as config_mod, localcmd, gamekit
    from clicker import phone as phone_mod

    folder = tempfile.mkdtemp(prefix="clicker_fast_game_")
    keys = ("CLICKER_GAMES_DIR", "CLICKER_NO_OPEN")
    old_env = {k: os.environ.get(k) for k in keys}
    os.environ["CLICKER_GAMES_DIR"] = folder
    os.environ["CLICKER_NO_OPEN"] = "1"
    try:
        out = localcmd.try_local("make me a game about a jumping cat", {"accent": "#22d3ee"})
        games = gamekit.game_folders(folder)
        check("plain game request builds a playable game at once without the AI",
              bool(out) and "Built your game right away" in out and len(games) == 1
              and os.path.isfile(os.path.join(games[0]["folder"], "index.html")), str(out)[:200])
        out2 = localcmd.try_local("play a game", {"accent": "#22d3ee"})
        check("play a game opens a saved game at once", bool(out2) and ("Opening your game" in out2 or "opened it to play" in out2), str(out2)[:200])
        out3 = localcmd.try_local("play my games", {})
        check("play my games opens the games folder", bool(out3) and "games folder" in out3, str(out3)[:160])
        out4 = localcmd.try_local("what can you do", {})
        check("help answers at once locally", bool(out4) and "make and open games" in out4, str(out4)[:120])
    finally:
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(folder, ignore_errors=True)

    class StreamHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if payload.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                events = [
                    {"choices": [{"delta": {"content": "Hello "}}]},
                    {"choices": [{"delta": {"content": "world."}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_s1", "type": "function", "function": {"name": "x", "arguments": "{\"a\": 1}"}}]}}]},
                ]
                for ev in events:
                    self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode("utf-8"))
                self.wfile.write(b"data: [DONE]\n\n")
                return
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "Plain answer"}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        cfg = {"provider": "custom", "api_key": "sk-test", "base_url": "http://127.0.0.1:%d/v1" % port,
               "model": "mock", "max_tokens": 200}
        parts = []
        msg = ai_mod.chat([{"role": "user", "content": "hi"}], cfg,
                          tools=[{"type": "function", "function": {"name": "x", "parameters": {}}}],
                          on_text=parts.append)
        check("streamed replies show text as it arrives and keep tool calls",
              msg.get("content") == "Hello world." and "Hello " in parts and parts[-1] == "Hello world."
              and len(msg.get("tool_calls") or []) == 1
              and msg["tool_calls"][0]["function"]["name"] == "x"
              and json.loads(msg["tool_calls"][0]["function"]["arguments"]) == {"a": 1},
              str((msg, parts))[:300])
        plain = ai_mod.chat([{"role": "user", "content": "hi"}], cfg)
        check("non-stream replies still work", plain.get("content") == "Plain answer", str(plain)[:160])
    finally:
        server.shutdown()
        server.server_close()

    jarvis_src = open("clicker/jarvis.py", encoding="utf-8").read()
    app_src = open("clicker/app.py", encoding="utf-8").read()
    tray_src = open("clicker/tray.py", encoding="utf-8").read()
    ai_src = open("clicker/ai.py", encoding="utf-8").read()
    agent_src = open("clicker/agent.py", encoding="utf-8").read()
    cfg_default = config_mod.default_config()
    check("PC Jarvis has a tiny top screen and a unified settings panel",
          all(s in jarvis_src for s in ("class JarvisMini", "def minimize", "def toggle_settings", "JARVIS SETTINGS",
                                          "Listen as I speak", "def stream_reply", "def _quick_save", "Live voice"))
          and all(s in app_src for s in ("def show_mini", "def toggle_mini", "def _maybe_start_jarvis_live_voice",
                                            "def stream_text", "_speak_after_early", "_early_spoken"))
          and "Mini Jarvis" in tray_src and cfg_default.get("jarvis_live_listen") is True
          and cfg_default.get("stream_replies") is True, "PC Jarvis mini/settings strings missing")
    check("PC replies stream text and start the first sentence early",
          "def _post_stream" in ai_src and "on_text=stream_cb" in agent_src
          and "_first_sentence" in app_src and "Speaking..." in jarvis_src
          and all(s in app_src for s in ("_queue_speech", "_speech_queue", "speak_narration",
                                           "_reset_speech_queue", "_speech_item_done", "_unspoken_speech"))
          and "_early_token" not in app_src)

    from types import SimpleNamespace
    from clicker import app as app_mod
    from clicker import jarvis as jarvis_mod

    class QueuedSpeaker:
        def __init__(self):
            self.calls = []
            self.current = None
            self.on_done = None
            self.interruptions = 0

        def speak(self, text, rate=1.0, prefer=None, edge_voice=None, on_done=None, pitch=0):
            if self.current is not None:
                self.interruptions += 1
            self.current = text
            self.on_done = on_done
            self.calls.append(text)

        def finish(self):
            cb = self.on_done
            self.current = None
            self.on_done = None
            if cb:
                cb()

        def stop(self):
            self.current = None
            self.on_done = None

        def is_active(self):
            return self.current is not None

    scfg = config_mod.default_config()
    scfg.update({"speak": True, "speech_rate": 1.0, "persona": "jarvis"})

    def make_speech_app():
        f = object.__new__(app_mod.ClickerApp)
        f.cfg = dict(scfg)
        f.speaker = QueuedSpeaker()
        f.pet_states = []
        f.set_pet = lambda s: f.pet_states.append(s)
        f.post = lambda fn: fn()
        f.root = SimpleNamespace(after=lambda ms, fn: None)
        f.busy = True
        f._stream_text = ""
        f._early_spoken = ""
        f._speech_queue = []
        f._speech_epoch = 0
        f._speech_running = False
        f._speech_gen = 0
        f.jarvis_win = None
        f.realtime_voice = None
        f._last_spoken_text = ""
        return f

    f1 = make_speech_app()
    done1 = []
    reply = "Hello there, this is Jarvis. The second sentence is here. And a third one too."
    for cut in range(4, len(reply) + 1, 4):
        app_mod.ClickerApp.stream_text(f1, reply[:cut])
    check("streamed speech starts once on the first sentence",
          f1.speaker.calls == ["Hello there, this is Jarvis."] and f1.speaker.interruptions == 0,
          str(f1.speaker.calls))
    early1 = f1._early_spoken
    f1._early_spoken = ""
    app_mod.ClickerApp._speak_after_early(f1, reply, early1, on_done=lambda: done1.append(1))
    check("the rest of streamed speech waits and does not cut off the first sentence",
          f1.speaker.calls == ["Hello there, this is Jarvis."] and len(f1._speech_queue) == 1,
          str((f1.speaker.calls, f1._speech_queue)))
    while f1.speaker.current is not None:
        f1.speaker.finish()
    check("streamed speech speaks each part once without repeating or cutting off",
          f1.speaker.calls == ["Hello there, this is Jarvis.",
                               "The second sentence is here. And a third one too."]
          and f1.speaker.interruptions == 0 and done1 == [1] and f1.pet_states[-1] == "idle",
          str(f1.speaker.calls))

    f2 = make_speech_app()
    done2 = []
    narration = "I will open Notepad now. Then I will type your note."
    final = "I finished opening Notepad now. Your note is saved on the screen."
    app_mod.ClickerApp.stream_text(f2, narration)
    app_mod.ClickerApp.speak_narration(f2, narration)
    f2._early_spoken = ""
    app_mod.ClickerApp.stream_text(f2, final)
    early2 = f2._early_spoken
    f2._early_spoken = ""
    app_mod.ClickerApp._speak_after_early(f2, final, early2, on_done=lambda: done2.append(1))
    while f2.speaker.current is not None:
        f2.speaker.finish()
    check("tool narration and final answer are queued without cutting each other off",
          f2.speaker.calls == ["I will open Notepad now.", "Then I will type your note.",
                               "I finished opening Notepad now.", "Your note is saved on the screen."]
          and f2.speaker.interruptions == 0 and done2 == [1], str(f2.speaker.calls))

    f2b = make_speech_app()
    app_mod.ClickerApp.stream_text(f2b, "I will open **Notepad** now. Then I will type your note.")
    app_mod.ClickerApp.speak_narration(f2b, "I will open Notepad now! Then I will type your note.")
    while f2b.speaker.current is not None:
        f2b.speaker.finish()
    check("changed narration first sentence is not repeated and its rest still plays",
          f2b.speaker.calls == ["I will open Notepad now.", "Then I will type your note."]
          and f2b.speaker.interruptions == 0, str(f2b.speaker.calls))

    f2c = make_speech_app()
    done2c = []
    app_mod.ClickerApp.stream_text(f2c, "**Open Notepad** now. Then type your note.")
    early2c = f2c._early_spoken
    f2c._early_spoken = ""
    app_mod.ClickerApp._speak_after_early(f2c, "Open Notepad now! Then type your note.", early2c,
                                         on_done=lambda: done2c.append(1))
    while f2c.speaker.current is not None:
        f2c.speaker.finish()
    check("changed final first sentence is not repeated and the rest of the reply plays",
          f2c.speaker.calls == ["Open Notepad now.", "Then type your note."]
          and f2c.speaker.interruptions == 0 and done2c == [1], str(f2c.speaker.calls))

    f2d = make_speech_app()
    done2d = []
    app_mod.ClickerApp.stream_text(f2d, "Only one sentence here.")
    early2d = f2d._early_spoken
    f2d._early_spoken = ""
    app_mod.ClickerApp._speak_after_early(f2d, "Only one sentence here.", early2d,
                                         on_done=lambda: done2d.append(1))
    while f2d.speaker.current is not None:
        f2d.speaker.finish()
    check("single-sentence reply calls done once and returns the pet to idle",
          f2d.speaker.calls == ["Only one sentence here."] and done2d == [1]
          and f2d.speaker.interruptions == 0 and f2d.pet_states[-1] == "idle",
          str((f2d.speaker.calls, done2d, f2d.pet_states)))

    f3 = make_speech_app()
    app_mod.ClickerApp._queue_speech(f3, "First long sentence.")
    app_mod.ClickerApp._queue_speech(f3, "Second sentence to drop.")
    f3.speaker.stop()
    app_mod.ClickerApp._reset_speech_queue(f3)
    check("stopping a task clears queued speech",
          f3._speech_queue == [] and not f3._speech_running and f3.speaker.current is None,
          str((f3._speech_queue, f3._speech_running)))

    try:
        mroot = tk.Tk()
        mroot.withdraw()
        opened = []
        talked = []

        class JarvisStub:
            def talk(self):
                talked.append(1)

        mini_app = SimpleNamespace(root=mroot, cfg=dict(scfg), pet=SimpleNamespace(state="idle"), busy=False,
                                   bar=SimpleNamespace(recording=False), open_jarvis=lambda: opened.append(1),
                                   jarvis_win=JarvisStub())
        mini = jarvis_mod.JarvisMini(mini_app)
        mini.show()
        for _ in range(3):
            mroot.update()
        check("Mini orb creates a top-most 112 orb with drawn shapes",
              mini.win.overrideredirect() and bool(mini.win.attributes("-topmost"))
              and mini.win.winfo_width() >= 100 and mini.win.winfo_exists()
              and len(mini.canvas.find_all()) > 20 and mini.win.geometry().startswith("112x112"),
              str((mini.win.geometry(), len(mini.canvas.find_all()), mini.win.overrideredirect(),
                   mini.win.attributes("-topmost"), mini.win.winfo_width(), mini.win.winfo_viewable())))
        mini._press(SimpleNamespace(x_root=100, y_root=100))
        mini._release(None)
        check("clicking Mini orb opens Jarvis", opened == [1], str(opened))
        mini.talk()
        check("right-clicking Mini orb opens Jarvis and starts talk",
              talked == [1] and len(opened) == 2, str((talked, opened)))
        before = len(opened)
        mini._press(SimpleNamespace(x_root=100, y_root=100))
        mini._drag_move(SimpleNamespace(x_root=140, y_root=130))
        drag_moved = mini._moved
        geo_after_drag = mini.win.geometry()
        mini._release(None)
        mroot.update()
        check("dragging Mini orb moves it and does not open Jarvis",
              drag_moved and len(opened) == before and "+752+38" in geo_after_drag,
              str((drag_moved, len(opened) - before, geo_after_drag)))
        mini.close()
        mroot.destroy()
    except Exception as exc:
        check("Mini orb UI test ran", False, repr(exc))

    page = phone_mod.PHONE_PAGE
    check("phone Jarvis can change the voice model and control the PC",
          all(s in page for s in ('id="jaVoice"', 'id="jaSaveVoice"', 'id="jaManageVoices"',
                                  'id="jsVoiceBtn"', 'id="jsPcBtn"', 'id="jsPcPanel"',
                                  "function loadJarvisVoices", "Control your PC from this phone")))
    standalone_src = open("android/assets/standalone.html", encoding="utf-8").read()
    check("Android app can change its voice model, change AI model and connect to PC",
          all(s in standalone_src for s in ('id="voicePanel"', 'id="deviceVoiceSelect"', 'id="jsVoiceBtn"',
                                             'id="jsPcBtn"', 'voiceName', 'A.speakWithVoice', 'Voice model',
                                             'id="speakToggle"')))


def test_downloads_and_mac():
    from clicker import mac_app, prompt

    repo = "https://github.com/solo23cute/clicker"
    pages = "https://solo23cute.github.io/clicker/"
    check("Mac launcher imports and has chat, phone and QR methods", hasattr(mac_app, "MacClicker")
          and all(hasattr(mac_app.MacClicker, name) for name in ("ask_ai", "remote_ask", "show_qr", "open_phone"))
          and "Windows feature" in open("clicker/mac_app.py", encoding="utf-8").read())
    runner = open("run_mac.command", encoding="utf-8").read()
    mac_doc = open("MAC.md", encoding="utf-8").read()
    req_mac = open("requirements-mac.txt", encoding="utf-8").read()
    check("Mac runner installs packages and starts the Mac app from GitHub source",
          "python3 -m clicker.mac_app" in runner and "requirements-mac.txt" in runner
          and "pillow" in req_mac.lower() and "qrcode" in req_mac.lower()
          and "github.com/solo23cute/clicker" in mac_doc and "git clone" in mac_doc
          and "Windows only" in mac_doc and "not been run on a real Mac" in mac_doc)
    index = open("docs/index.html", encoding="utf-8").read()
    ios = open("docs/ios.html", encoding="utf-8").read()
    manifest = json.load(open("docs/ios-manifest.webmanifest", encoding="utf-8"))
    check("download page has Android APK QR, iPhone QR and Mac GitHub steps",
          repo + "/raw/main/downloads/Clicker.apk" in index and pages + "ios.html" in index
          and "qr-android.png" in index and "qr-ios.png" in index
          and "run_mac.command" in index and "github.com/solo23cute/clicker" in index)
    check("iPhone page is a Home Screen web app that opens the PC phone link",
          "apple-mobile-web-app-capable" in ios and "apple-touch-icon" in ios
          and "Add to Home Screen" in ios and "/api/" not in ios
          and "localStorage" in ios and "clickerPhoneLink" in ios
          and manifest.get("display") == "standalone" and manifest.get("start_url") == "ios.html")
    qr_files = ["docs/qr-android.png", "docs/qr-ios.png", "qr_android_apk.png", "qr_ios_install.png",
                "dist/qr_android_apk.png", "dist/qr_ios_app.png"]
    good_qr = True
    for rel in qr_files:
        try:
            raw = open(rel, "rb").read()
            good_qr = good_qr and raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) > 500
        except OSError:
            good_qr = False
    check("Android and iOS QR code images exist and are real PNG files", good_qr)
    local_qr = open("dist/clicker_download_qr.html", encoding="utf-8").read()
    check("local QR page shows both codes and links", "data:image/png;base64," in local_qr
          and repo + "/raw/main/downloads/Clicker.apk" in local_qr and pages + "ios.html" in local_qr)
    app_src = open("clicker/app.py", encoding="utf-8").read()
    readme = open("README.md", encoding="utf-8").read()
    check("phone window, README and prompt explain iPhone QR, APK and Mac limits",
          "Clicker web app for iPhone and Android" in app_src and "qr_photos" in app_src
          and repo in readme and "qr_android_apk.png" in readme and "qr_ios_install.png" in readme
          and "MAC.md" in readme and "github.com/solo23cute/clicker" in prompt.SYSTEM_PROMPT
          and "Share > Add to Home Screen" in prompt.SYSTEM_PROMPT
          and "Windows only" in prompt.SYSTEM_PROMPT)


def test_ai_accounts():
    import shutil
    from clicker import ai, ai_accounts, config as config_mod, phone as phone_mod

    folder = tempfile.mkdtemp(prefix="clicker_ai_accounts_")
    old_env = {}
    env_keys = ("CLICKER_CONFIG", "CODEX_HOME", "CLICKER_GEMINI_HOME", "CLICKER_CODEX_BIN", "CLICKER_AGY_BIN",
                "CLICKER_GEMINI_BIN", "GEMINI_API_KEY", "GOOGLE_AI_STUDIO_API_KEY")
    for key in env_keys:
        old_env[key] = os.environ.get(key)
    try:
        codex_dir = os.path.join(folder, "codex_home")
        os.makedirs(codex_dir, exist_ok=True)
        with open(os.path.join(codex_dir, "models_cache.json"), "w", encoding="utf-8") as f:
            json.dump({"models": [
                {"slug": "gpt-hidden", "display_name": "Hidden", "visibility": "hide", "priority": 1},
                {"slug": "gpt-6-luna", "display_name": "GPT-6-Luna", "description": "Fast and affordable", "visibility": "list", "priority": 2},
                {"slug": "gpt-5.6-luna", "display_name": "GPT-5.6-Luna", "description": "Legacy fast model", "visibility": "list", "priority": 4},
            ]}, f)
        fake_codex = os.path.join(folder, "fake_codex.py")
        with open(fake_codex, "w", encoding="utf-8") as f:
            f.write("\n".join([
                "import sys, json",
                "args = sys.argv[1:]",
                "if args[:2] == ['login', 'status']:",
                "    print('Logged in using ChatGPT'); sys.exit(0)",
                "if args and args[0] == 'exec':",
                "    try: sys.stdin.read()",
                "    except Exception: pass",
                "    print(json.dumps({'type':'thread.started','thread_id':'t1'}))",
                "    print(json.dumps({'type':'item.completed','item':{'id':'i1','type':'agent_message','text':'fake codex reply'}}))",
                "    print(json.dumps({'type':'turn.completed'})); sys.exit(0)",
                "sys.exit(0 if args and args[0] == 'login' else 1)",
            ]))
        fake_codex_cmd = os.path.join(folder, "codex.cmd")
        with open(fake_codex_cmd, "w", encoding="utf-8") as f:
            f.write('@echo off\n"%s" "%s" %%*\n' % (sys.executable, fake_codex))
        fake_agy = os.path.join(folder, "fake_agy.py")
        with open(fake_agy, "w", encoding="utf-8") as f:
            f.write("\n".join([
                "import sys, json",
                "args = sys.argv[1:]",
                "if args[:2] == ['login', '--status']:",
                "    print('Signed in as test@example.com (Google OAuth).'); sys.exit(0)",
                "if args and args[0] == 'login': sys.exit(0)",
                "if args and args[0] == 'models':",
                "    print('Fetching available models...')",
                "    print('gemini-helium-high\\tGemini Helium (High)')",
                "    print('gemini-helium-low\\tGemini Helium (Low)')",
                "    sys.exit(0)",
                "if '--input-format' in args:",
                "    try: sys.stdin.read()",
                "    except Exception: pass",
                "    print(json.dumps({'event':'result','result':{'status':'SUCCESS','response':'fake gemini reply'}})); sys.exit(0)",
                "sys.exit(1)",
            ]))
        fake_agy_cmd = os.path.join(folder, "agy.cmd")
        with open(fake_agy_cmd, "w", encoding="utf-8") as f:
            f.write('@echo off\n"%s" "%s" %%*\n' % (sys.executable, fake_agy))
        os.environ["CLICKER_CONFIG"] = os.path.join(folder, "config.json")
        os.environ["CODEX_HOME"] = codex_dir
        os.environ["CLICKER_GEMINI_HOME"] = os.path.join(folder, "gemini_home")
        os.environ["CLICKER_CODEX_BIN"] = fake_codex_cmd
        os.environ["CLICKER_AGY_BIN"] = fake_agy_cmd
        os.environ.pop("CLICKER_GEMINI_BIN", None)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GOOGLE_AI_STUDIO_API_KEY", None)
        cfg = config_mod.default_config("ollama")
        cfg.update({"api_key": "ollama-keep", "base_url": "http://localhost:11434/v1", "model": "test"})
        catalog = ai_accounts.model_catalog(cfg)
        by = {a["provider"]: a for a in catalog.get("accounts", [])}
        check("account catalog finds ChatGPT and Google sign-ins and recommends phone and PC models",
              by.get("chatgpt", {}).get("connected") is True
              and by.get("chatgpt", {}).get("phone_model") == "gpt-6-luna"
              and by.get("chatgpt", {}).get("pc_model") == "gpt-6-luna"
              and [m["id"] for m in by.get("chatgpt", {}).get("models", [])] == ["gpt-6-luna", "gpt-5.6-luna"]
              and by.get("gemini_cli", {}).get("connected") is True
              and by.get("gemini_cli", {}).get("phone_model") == "gemini-helium-low"
              and by.get("gemini_cli", {}).get("pc_model") == "gemini-helium-high",
              str(catalog)[:300])
        r1 = ai_accounts.switch_model(cfg, "chatgpt", "", surface="phone")
        saved1 = json.load(open(os.environ["CLICKER_CONFIG"], encoding="utf-8"))
        r2 = ai_accounts.switch_model(cfg, "gemini_cli", "gemini-helium-high", surface="pc")
        saved2 = json.load(open(os.environ["CLICKER_CONFIG"], encoding="utf-8"))
        r3 = ai_accounts.switch_model(cfg, "chatgpt", "", surface="pc")
        bad = ai_accounts.switch_model(cfg, "gemini_cli", "not-a-model")
        check("both sign-ins stay saved and model switching works for PC and phone",
              r1.get("ok") and saved1.get("provider") == "chatgpt" and saved1.get("model") == "gpt-6-luna"
              and saved1.get("base_url") == "" and saved1.get("api_key") == ""
              and saved1.get("provider_profiles", {}).get("ollama", {}).get("api_key") == "ollama-keep"
              and r2.get("ok") and saved2.get("provider") == "gemini_cli" and saved2.get("model") == "gemini-helium-high"
              and saved2.get("base_url") == "" and saved2.get("api_key") == ""
              and saved2.get("provider_profiles", {}).get("chatgpt", {}).get("model") == "gpt-6-luna"
              and saved2.get("provider_profiles", {}).get("ollama", {}).get("api_key") == "ollama-keep"
              and r3.get("ok") and cfg.get("provider") == "chatgpt" and cfg.get("model") == "gpt-6-luna"
              and not bad.get("ok"),
              str({"r3": r3, "bad": bad, "s1": {"p": saved1.get("provider"), "m": saved1.get("model"),
                  "url": saved1.get("base_url"), "key": saved1.get("api_key"), "profiles": saved1.get("provider_profiles")},
                  "s2": {"p": saved2.get("provider"), "m": saved2.get("model"), "url": saved2.get("base_url"),
                  "key": saved2.get("api_key"), "profiles": saved2.get("provider_profiles")}})[:900])
        r_codex = ai.chat([{"role": "user", "content": "hi"}], dict(cfg, provider="chatgpt", model="gpt-6-luna"), timeout=20)
        r_gem = ai.chat([{"role": "user", "content": "hi"}], dict(cfg, provider="gemini_cli", model="gemini-helium-low"), timeout=20)
        r_long = ai.chat([{"role": "system", "content": "x" * 40000}, {"role": "user", "content": "long prompt"}],
                         dict(cfg, provider="gemini_cli", model="gemini-helium-low"), timeout=20)
        acc_src = open("clicker/ai_accounts.py", encoding="utf-8").read()
        check("chat routes ChatGPT accounts to Codex and Gemini accounts to Antigravity CLI",
              r_codex.get("content") == "fake codex reply" and r_gem.get("content") == "fake gemini reply"
              and r_long.get("content") == "fake gemini reply"
              and '"--input-format", "stream-json"' in acc_src and '"--output-format", "stream-json"' in acc_src
              and "text-to-speech" in acc_src,
              str((r_codex, r_gem, r_long))[:260])
        login_g = ai_accounts.start_login("gemini_cli")
        check("Gemini sign-in button launches Antigravity CLI login", login_g.get("ok") and "Google sign-in" in login_g.get("message", ""), str(login_g))

        class FakeResp:
            def __init__(self, data):
                self.data = data
            def read(self):
                return self.data
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        fake_payload = json.dumps({"models": [
            {"name": "models/gemini-2.5-flash-preview-tts", "displayName": "Gemini 2.5 Flash TTS", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-chat", "displayName": "Gemini Chat", "supportedGenerationMethods": ["generateContent"]},
        ]}).encode("utf-8")
        orig_open = ai_accounts.urllib.request.urlopen
        ai_accounts.urllib.request.urlopen = lambda *a, **k: FakeResp(fake_payload)
        try:
            picked = ai_accounts.gemini_api_models("test-key")
        finally:
            ai_accounts.urllib.request.urlopen = orig_open
        check("Gemini API model list leaves out audio and image models", [m["id"] for m in picked] == ["gemini-chat"], str(picked))
        phone_src = open("clicker/phone.py", encoding="utf-8").read()
        page = phone_mod.PHONE_PAGE
        app_src = open("clicker/app.py", encoding="utf-8").read()
        standalone_src = open("android/assets/standalone.html", encoding="utf-8").read()
        check("phone and PC have AI account sign-in and model switch controls",
              all(s in page for s in ('id="jsAiBtn"', 'id="jaAiPanel"', 'id="jaAiProvider"', 'id="jaAiModel"',
                                      'id="jaAiApply"', 'id="jaAiSignChatGPT"', 'id="jaAiSignGemini"',
                                      "function loadJarvisAi", "function jarvisAiSelect", "/api/ai/select"))
              and all(s in phone_src for s in ('"/api/ai"', '"/api/ai/select"', '"/api/ai/login"', '"/api/ai/key"'))
              and all(s in app_src for s in ("class AccountsWindow", "Sign in with ChatGPT", "Sign in with Google",
                                              "Use phone pick", "Use PC pick", "AI Accounts", "self.form_canvas",
                                              "self.form_canvas.yview", "accounts_win", "owner.win.attributes"))
              and "sign in to your ChatGPT or Google Gemini account" in standalone_src)
    finally:
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
