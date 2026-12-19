"""A local-only HTTP bridge so trusted local tools and the Clicker Chrome extension can talk to Clicker."""

import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class LocalBridge:
    """Listens on 127.0.0.1 only.

    Existing paths: GET /health, GET /ask, POST /ask, POST /stop, POST /panel.
    Chrome extension paths: GET /extension/next, GET /extension/status, POST /extension/send,
    POST /extension/result. The bridge sends no CORS allow header; the extension uses its host
    permission for 127.0.0.1 so random web pages cannot call the bridge from a browser tab.
    """

    def __init__(self, app):
        try:
            port = int(app.cfg.get("bridge_port") or 0)
        except (TypeError, ValueError):
            port = 0
        self.app = app
        self.port = port
        self.server = None
        self.thread = None
        self.lock = threading.RLock()
        self.queue = []
        self.waiting = {}
        self.latest_context = {}
        self.last_seen = 0.0
        self.last_poll = 0.0

    # --- extension helpers ---
    def extension_connected(self, window=12.0):
        with self.lock:
            return bool(self.last_seen and (time.time() - self.last_seen) <= float(window))

    def extension_status(self):
        with self.lock:
            connected = bool(self.last_seen and (time.time() - self.last_seen) <= 12.0)
            context = dict(self.latest_context or {})
            return {
                "connected": connected,
                "last_seen": self.last_seen,
                "last_poll": self.last_poll,
                "queued": len(self.queue),
                "waiting": len(self.waiting),
                "has_context": bool(context),
                "title": context.get("title", ""),
                "url": context.get("url", ""),
            }

    def browser_command(self, action, params=None, timeout=20):
        """Queue a browser command for the Chrome extension and wait for its result."""
        action = str(action or "").strip()
        if not action:
            return {"ok": False, "error": "No browser action was given."}
        if not self.extension_connected():
            return {
                "ok": False,
                "error": ("Clicker Chrome extension is not connected. Load the chrome_extension folder in "
                          "Chrome (chrome://extensions, Developer mode, Load unpacked), keep Chrome open, "
                          "and click the Clicker extension icon once."),
            }
        cid = "c" + uuid.uuid4().hex[:12]
        waiter = {"event": threading.Event()}
        with self.lock:
            self.waiting[cid] = waiter
            self.queue.append({"id": cid, "action": action, "params": dict(params or {})})
        finished = waiter["event"].wait(max(1.0, float(timeout)))
        with self.lock:
            self.waiting.pop(cid, None)
            if not finished:
                self.queue = [c for c in self.queue if c.get("id") != cid]
        if not finished:
            return {
                "ok": False,
                "error": ("Chrome did not answer in %d seconds. Check that Chrome is open and the "
                          "Clicker extension is enabled." % int(timeout)),
            }
        result = waiter.get("result")
        if waiter.get("ok") and action == "get_page" and isinstance(result, dict):
            with self.lock:
                self.latest_context = {
                    "action": "tab", "title": str(result.get("title") or "")[:300],
                    "url": str(result.get("url") or "")[:2000], "text": str(result.get("text") or "")[:40000],
                    "selection": str(result.get("selection") or "")[:20000],
                    "tabId": int(result.get("tabId") or 0), "received": time.time(),
                }
        return {"ok": bool(waiter.get("ok")), "result": result,
                "error": str(waiter.get("error") or "")}

    def _finish_command(self, command_id, ok, result=None, error=""):
        with self.lock:
            waiter = self.waiting.get(command_id)
            if waiter is None:
                return False
            waiter["ok"] = ok
            waiter["result"] = result
            waiter["error"] = error
            waiter["event"].set()
            return True

    # --- server ---
    def start(self):
        if self.port <= 0:
            return
        app = self.app
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, payload):
                data = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _json_body(self, raw):
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                    return body if isinstance(body, dict) else {}
                except ValueError:
                    return {}

            def do_GET(self):
                url = urlparse(self.path)
                if url.path == "/health":
                    self._send(200, {"ok": True, "app": "Clicker",
                                     "extension_connected": bridge.extension_connected()})
                    return
                if url.path == "/extension/status":
                    status = bridge.extension_status()
                    status["ok"] = True
                    self._send(200, status)
                    return
                if url.path == "/extension/context":
                    with bridge.lock:
                        context = dict(bridge.latest_context or {})
                    self._send(200, {"ok": True, "context": context})
                    return
                if url.path == "/extension/next":
                    now = time.time()
                    with bridge.lock:
                        bridge.last_seen = now
                        bridge.last_poll = now
                        command = bridge.queue.pop(0) if bridge.queue else None
                    self._send(200, {"ok": True, "command": command})
                    return
                if url.path == "/ask":
                    text = (parse_qs(url.query).get("q") or [""])[0].strip()
                    if not text:
                        self._send(400, {"ok": False, "error": "Add ?q=your question"})
                        return
                    app.post(lambda t=text: app.request_from_bridge(t))
                    self._send(200, {"ok": True})
                    return
                self._send(404, {"ok": False, "error": "Unknown path"})

            def do_POST(self):
                url = urlparse(self.path)
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                except ValueError:
                    length = 0
                raw = self.rfile.read(length) if length > 0 else b""
                if url.path == "/stop":
                    app.post(app.cancel_running)
                    self._send(200, {"ok": True})
                    return
                if url.path == "/panel":
                    app.post(app.open_panel)
                    self._send(200, {"ok": True})
                    return
                if url.path == "/ask":
                    text = ""
                    body = self._json_body(raw)
                    if body:
                        text = str(body.get("text", "")).strip()
                    else:
                        text = raw.decode("utf-8", "replace").strip()
                    if not text:
                        self._send(400, {"ok": False, "error": 'Send JSON like {"text": "your question"}'})
                        return
                    app.post(lambda t=text: app.request_from_bridge(t))
                    self._send(200, {"ok": True})
                    return
                if url.path == "/extension/send":
                    body = self._json_body(raw)
                    tab = body.get("tab") if isinstance(body.get("tab"), dict) else {}
                    action = str(body.get("action") or "tab").strip().lower()
                    selection = str(tab.get("selection") or body.get("selection") or "")[:20000]
                    page_text = str(tab.get("text") or body.get("text") or "")[:40000]
                    title = str(tab.get("title") or body.get("title") or "")[:300]
                    page_url = str(tab.get("url") or body.get("url") or "")[:2000]
                    try:
                        tab_id = int(tab.get("tabId") or body.get("tabId") or 0)
                    except (TypeError, ValueError):
                        tab_id = 0
                    prompt = str(body.get("prompt") or "").strip()[:2000]
                    if not (title or page_url or selection or page_text or prompt):
                        self._send(400, {"ok": False, "error": "Nothing was sent from the tab."})
                        return
                    context = {"action": action, "title": title, "url": page_url, "text": page_text,
                               "selection": selection, "tabId": tab_id, "received": time.time()}
                    with bridge.lock:
                        bridge.latest_context = context
                        bridge.last_seen = time.time()
                    if action == "ask" or prompt:
                        question = prompt or "Tell me what this page is about and help me with it."
                        lines = ["The user sent this from their Chrome browser."]
                        if title:
                            lines.append("Tab title: " + title)
                        if page_url:
                            lines.append("Tab address: " + page_url)
                        if selection:
                            lines.append("Selected text: " + selection[:6000])
                        if page_text and (not selection or len(page_text) <= 12000):
                            lines.append("Page text:\n" + page_text[:5000])
                        full = question + "\n\n" + "\n".join(lines)
                        app.post(lambda t=full: app.request_from_bridge(t))
                        message = "Sent to Clicker. Check the Clicker ask bar or Jarvis screen."
                    else:
                        method = getattr(app, "receive_extension_context", None)
                        if callable(method):
                            app.post(lambda c=dict(context): method(c))
                        message = ("Selected text received by Clicker." if selection and action == "selection"
                                   else "Current tab received by Clicker.")
                    self._send(200, {"ok": True, "message": message, "connected": True})
                    return
                if url.path == "/extension/result":
                    body = self._json_body(raw)
                    command_id = str(body.get("id") or "")
                    if not command_id:
                        self._send(400, {"ok": False, "error": "Missing command id."})
                        return
                    with bridge.lock:
                        bridge.last_seen = time.time()
                    handled = bridge._finish_command(command_id, bool(body.get("ok", False)),
                                                     body.get("result"), str(body.get("error") or ""))
                    self._send(200, {"ok": True, "handled": handled})
                    return
                self._send(404, {"ok": False, "error": "Unknown path"})

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        except OSError as exc:
            print("Local bridge is off:", exc)
            self.server = None
            return
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        print("Local bridge: http://127.0.0.1:%d (GET /health, POST /ask, POST /stop, POST /panel, "
              "/extension/* for Chrome)" % self.port)

    def stop(self):
        server = self.server
        self.server = None
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
            except Exception:
                pass
        with self.lock:
            for waiter in self.waiting.values():
                waiter["ok"] = False
                waiter["error"] = "Clicker is stopping."
                waiter["event"].set()
            self.waiting = {}
            self.queue = []
