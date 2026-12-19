"""Screen capture and monitor geometry for Windows."""

import ctypes
import io
import os
from ctypes import wintypes


def set_dpi_aware():
    """Make coordinates match real screen pixels on scaled displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen():
    """Return (left, top, width, height) of all monitors together."""
    try:
        u = ctypes.windll.user32
        x = u.GetSystemMetrics(76)
        y = u.GetSystemMetrics(77)
        w = u.GetSystemMetrics(78)
        h = u.GetSystemMetrics(79)
        if w > 0 and h > 0:
            return x, y, w, h
        return 0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    except Exception:
        return 0, 0, 1920, 1080


def cursor_pos():
    try:
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return 0, 0


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


def monitor_for_point(x, y):
    """Return (left, top, width, height) of the monitor nearest to a point."""
    try:
        u = ctypes.windll.user32
        u.MonitorFromPoint.argtypes = [_POINT, ctypes.c_ulong]
        u.MonitorFromPoint.restype = ctypes.c_void_p
        hmon = u.MonitorFromPoint(_POINT(int(x), int(y)), 2)
        if not hmon:
            return virtual_screen()
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
        if not u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return virtual_screen()
        r = mi.rcMonitor
        return r.left, r.top, r.right - r.left, r.bottom - r.top
    except Exception:
        return virtual_screen()


def capture_jpeg(max_width=1280, quality=80):
    """Grab all screens as JPEG bytes. Return (jpeg_bytes, (width, height))."""
    from PIL import ImageGrab

    img = ImageGrab.grab(all_screens=True)
    if img.width > max_width > 0:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, max(1, int(img.height * ratio))))
    if img.mode != "RGB":
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), (img.width, img.height)


def save_screenshot(path):
    """Save a PNG of all screens to path. Return (path, width, height)."""
    from PIL import ImageGrab

    target = str(path)
    folder = os.path.dirname(target)
    if folder:
        os.makedirs(folder, exist_ok=True)
    img = ImageGrab.grab(all_screens=True)
    img.save(target, "PNG")
    return target, img.width, img.height


def list_monitors():
    """Return a list of monitors: left, top, width, height, primary."""
    monitors = []
    try:
        user32 = ctypes.windll.user32

        class _MI(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", ctypes.c_ulong),
            ]

        EnumProc = ctypes.WINFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.POINTER(wintypes.RECT), ctypes.c_void_p,
        )

        def callback(hmon, _hdc, _lprect, _lparam):
            info = _MI()
            info.cbSize = ctypes.sizeof(_MI)
            user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MI)]
            if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcMonitor
                monitors.append({
                    "left": r.left, "top": r.top,
                    "width": r.right - r.left, "height": r.bottom - r.top,
                    "primary": bool(info.dwFlags & 1),
                })
            return 1

        user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, EnumProc, ctypes.c_void_p]
        user32.EnumDisplayMonitors(None, None, EnumProc(callback), None)
    except Exception:
        pass
    if not monitors:
        x, y, w, h = virtual_screen()
        monitors.append({"left": x, "top": y, "width": w, "height": h, "primary": True})
    return monitors
