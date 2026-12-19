"""Zip folders and share them on this PC or with a phone on the same Wi-Fi."""

import functools
import io
import os
import socket
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

_SERVERS = {}


def get_lan_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        finally:
            sock.close()
    except Exception:
        return ""


def zip_folder(folder, zip_path=None):
    """Zip a folder. Return (zip_path, size_in_bytes)."""
    folder = os.path.abspath(str(folder))
    if not os.path.isdir(folder):
        raise RuntimeError("That folder does not exist: %s" % folder)
    base = os.path.basename(folder.rstrip("\\/")) or "project"
    if not zip_path:
        zip_path = os.path.join(os.path.dirname(folder), base + ".zip")
    zip_path = str(zip_path)
    if not zip_path.lower().endswith(".zip"):
        zip_path += ".zip"
    parent = os.path.dirname(zip_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for root, _dirs, files in os.walk(folder):
            for name in files:
                full = os.path.join(root, name)
                archive.write(full, os.path.relpath(full, folder))
    return zip_path, os.path.getsize(zip_path)


def folder_zip_bytes(folder):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for root, _dirs, files in os.walk(folder):
            for name in files:
                full = os.path.join(root, name)
                archive.write(full, os.path.relpath(full, folder))
    return buffer.getvalue()


class _ShareHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.split("?")[0] == "/__download.zip":
            data = folder_zip_bytes(self.directory)
            name = os.path.basename(self.directory.rstrip("\\/")) or "project"
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="%s.zip"' % name)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


def make_qr(url, path):
    """Save a QR code PNG for the URL. Return the path, or "" if qrcode is missing."""
    try:
        import qrcode
    except Exception:
        return ""
    image = qrcode.make(url)
    image.save(path)
    return path


def share_folder(folder, port=8000, lan=True):
    """Serve a folder over HTTP for this PC and a phone on the same Wi-Fi."""
    folder = os.path.abspath(str(folder))
    if not os.path.isdir(folder):
        raise RuntimeError("That folder does not exist: %s" % folder)
    stop_share(folder)
    handler = functools.partial(_ShareHandler, directory=folder)
    bind_ip = "127.0.0.1"
    if lan:
        lan_ip = get_lan_ip()
        if lan_ip:
            bind_ip = lan_ip
    try:
        server = ThreadingHTTPServer((bind_ip, int(port)), handler)
    except OSError:
        server = ThreadingHTTPServer((bind_ip, 0), handler)
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _SERVERS[folder] = server
    base = "http://%s:%d/" % (bind_ip, actual_port)
    return {
        "folder": folder,
        "url": base,
        "zip_url": base + "__download.zip",
        "lan": bind_ip != "127.0.0.1",
        "port": actual_port,
    }


def stop_share(folder=None):
    """Stop one share server, or all of them when folder is None."""
    if folder is None:
        keys = list(_SERVERS.keys())
    else:
        keys = [os.path.abspath(str(folder))]
    stopped = 0
    for key in keys:
        server = _SERVERS.pop(key, None)
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
                stopped += 1
            except Exception:
                pass
    return stopped


def stop_shares():
    return stop_share(None)
