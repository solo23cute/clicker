"""Free HTTPS link for the phone page so Clicker works from anywhere.

Uses Cloudflare's free quick tunnel (trycloudflare.com). It needs no account,
but the PC must be on with Clicker open and it needs internet. The link is
random and changes each time the tunnel starts. The phone code still protects it.
"""

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from . import config as config_mod

DOWNLOAD_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
_SETUP_URL = "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
_URL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")

_lock = threading.Lock()
_state = {"status": "stopped", "url": "", "error": "", "port": 0, "detail": ""}
_proc = None
_thread = None
_stop_event = threading.Event()


def parse_tunnel_url(text):
    """Find the public trycloudflare.com address in cloudflared output."""
    match = _URL_RE.search(str(text or ""))
    return match.group(0).lower() if match else ""


def executable_path():
    """Where the cloudflared helper is kept on this PC."""
    custom = (os.environ.get("CLICKER_CLOUDFLARED") or "").strip()
    if custom:
        return custom
    if os.name == "nt":
        return os.path.join(config_mod.data_dir(), "cloudflared.exe")
    return os.path.join(config_mod.data_dir(), "cloudflared")


def find_cloudflared():
    """Return the path to cloudflared if it is installed, else ''."""
    found = shutil.which("cloudflared")
    if found:
        return found
    local = executable_path()
    if os.path.isfile(local) and os.path.getsize(local) > 100000:
        return local
    return ""


def download_cloudflared():
    """Download the official cloudflared helper once. Return its path."""
    if os.name != "nt":
        found = find_cloudflared()
        if found:
            return found
        raise RuntimeError(
            "The anywhere link needs cloudflared. Install it on this Mac with Homebrew: brew install cloudflared. "
            "Then tap Start anywhere link again."
        )
    dest = executable_path()
    folder = os.path.dirname(dest)
    os.makedirs(folder, exist_ok=True)
    part = dest + ".part"
    req = urllib.request.Request(DOWNLOAD_URL, headers={"User-Agent": "Clicker"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(part, "wb") as out:
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                out.write(chunk)
        if os.path.getsize(part) < 5000000:
            raise RuntimeError("The cloudflared download was too small. Check the internet connection and try again.")
        os.replace(part, dest)
    except Exception:
        try:
            if os.path.isfile(part):
                os.remove(part)
        except OSError:
            pass
        raise
    return dest


def get_status():
    """Thread-safe copy of the tunnel state."""
    with _lock:
        return dict(_state)


def public_url(code=""):
    """Return the public HTTPS phone link with the code, or ''."""
    with _lock:
        url = _state.get("url") or ""
    if not url:
        return ""
    link = url.rstrip("/") + "/"
    if code:
        link += "?code=" + urllib.parse.quote(str(code).strip().upper(), safe="")
    return link


def _set(**fields):
    with _lock:
        _state.update(fields)


def _run(port, allow_download):
    global _proc
    try:
        exe = find_cloudflared()
        if not exe:
            if not allow_download:
                _set(status="error", error="cloudflared is not installed. Tap Start anywhere link to get it.")
                return
            _set(status="starting", detail="Getting the free tunnel helper (about 60 MB, one time)...")
            exe = download_cloudflared()
        if _stop_event.is_set():
            return
        _set(status="starting", detail="Opening the anywhere link...")
        cmd = [exe, "tunnel", "--url", "http://127.0.0.1:%d" % int(port), "--no-autoupdate"]
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", bufsize=1, creationflags=flags if os.name == "nt" else 0)
        _proc = proc
        lines = queue.Queue()

        def _reader():
            try:
                for line in proc.stdout:
                    lines.put(line)
            except Exception:
                pass
            lines.put(None)

        threading.Thread(target=_reader, daemon=True).start()
        deadline = time.time() + 90
        found = ""
        tail = []
        while time.time() < deadline and not _stop_event.is_set():
            try:
                line = lines.get(timeout=1.0)
            except queue.Empty:
                if proc.poll() is not None:
                    break
                continue
            if line is None:
                break
            tail.append(line.strip())
            tail = tail[-6:]
            found = parse_tunnel_url(line)
            if found:
                break
        if found and not _stop_event.is_set():
            _set(status="running", url=found, error="", detail="")
            return
        if _stop_event.is_set():
            return
        detail = " ".join(t for t in tail[-2:] if t)[:180]
        _set(status="error", error="Could not open the anywhere link. Check the internet on the PC and try again. %s" % detail)
        try:
            proc.terminate()
        except Exception:
            pass
    except Exception as exc:
        if not _stop_event.is_set():
            _set(status="error", error=str(exc)[:240])
    finally:
        if _stop_event.is_set():
            with _lock:
                if _state.get("status") == "running":
                    _set(status="stopped", url="", detail="")


def start_tunnel(port, allow_download=True):
    """Start the free HTTPS tunnel in the background. Returns the state at once."""
    global _proc, _thread
    try:
        port = int(port)
    except (TypeError, ValueError):
        port = 0
    if port <= 0:
        _set(status="error", url="", error="Turn on the Clicker phone server first.", detail="")
        return get_status()
    if _thread is not None and _thread.is_alive():
        current = get_status()
        if current.get("port") == port and current.get("status") in ("starting", "running"):
            return current
        stop_tunnel()
    with _lock:
        _state.update({"status": "starting", "url": "", "error": "", "port": port, "detail": ""})
    _stop_event.clear()
    _thread = threading.Thread(target=_run, args=(port, bool(allow_download)), daemon=True)
    _thread.start()
    return get_status()


def stop_tunnel():
    """Stop the tunnel and close cloudflared."""
    global _proc, _thread
    _stop_event.set()
    proc = _proc
    _proc = None
    if proc is not None:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except Exception:
                proc.kill()
        except Exception:
            pass
    if _thread is not None and _thread.is_alive() and _thread is not threading.current_thread():
        _thread.join(timeout=2)
    _thread = None
    with _lock:
        _state.update({"status": "stopped", "url": "", "detail": ""})
    return get_status()
