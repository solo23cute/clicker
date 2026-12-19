"""A small local-only HTTP bridge so other trusted local tools can ask Clicker."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class LocalBridge:
    """Listens on 127.0.0.1 only. GET /health, POST /ask, POST /stop, POST /panel."""

    def __init__(self, app):
        try:
            port = int(app.cfg.get("bridge_port") or 0)
        except (TypeError, ValueError):
            port = 0
        self.app = app
        self.port = port
        self.server = None
        self.thread = None

    def start(self):
        if self.port <= 0:
            return
        app = self.app

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, payload):
                data = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urlparse(self.path)
                if url.path == "/health":
                    self._send(200, {"ok": True, "app": "Clicker"})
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
                    try:
                        body = json.loads(raw.decode("utf-8") or "{}")
                        if isinstance(body, dict):
                            text = str(body.get("text", "")).strip()
                    except ValueError:
                        text = raw.decode("utf-8", "replace").strip()
                    if not text:
                        self._send(400, {"ok": False, "error": 'Send JSON like {"text": "your question"}'})
                        return
                    app.post(lambda t=text: app.request_from_bridge(t))
                    self._send(200, {"ok": True})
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
        print("Local bridge: http://127.0.0.1:%d (GET /health, POST /ask, POST /stop, POST /panel)" % self.port)

    def stop(self):
        server = self.server
        self.server = None
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
            except Exception:
                pass
