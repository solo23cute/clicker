"""Global hotkeys using the Windows RegisterHotKey API."""

import ctypes
import threading
import traceback
from ctypes import wintypes

user32 = ctypes.windll.user32

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

_MODS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
}

_KEYS = {
    "space": 0x20,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "`": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    ";": 0xBA,
    "'": 0xDE,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
}
for _i in range(1, 13):
    _KEYS["f%d" % _i] = 0x6F + _i
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _KEYS[_c.lower()] = ord(_c)
for _d in "0123456789":
    _KEYS[_d] = ord(_d)


def parse_hotkey(text):
    """Return (modifier_flags, virtual_key). Raise ValueError on bad input."""
    tokens = [t.strip().lower() for t in str(text or "").replace("+", " ").split() if t.strip()]
    if not tokens:
        raise ValueError("The hotkey is empty. Use something like ctrl+alt+space.")
    mods = 0
    key = None
    for token in tokens:
        if token in _MODS:
            mods |= _MODS[token]
        elif token in _KEYS:
            if key is not None:
                raise ValueError("Use only one key in the hotkey, like ctrl+alt+space.")
            key = _KEYS[token]
        else:
            raise ValueError("I do not know the key '%s'. Use something like ctrl+alt+space." % token)
    if key is None:
        raise ValueError("Add a key to the hotkey, like ctrl+alt+space.")
    if mods == 0:
        raise ValueError("Add at least one modifier: ctrl, alt, shift or win.")
    return mods, key


class HotkeyThread(threading.Thread):
    """Listen for one global hotkey on its own thread."""

    def __init__(self, hotkey, callback, hotkey_id=1):
        super().__init__(daemon=True)
        self.hotkey = hotkey
        self.callback = callback
        self.hotkey_id = hotkey_id
        self.error = None
        self.ready = threading.Event()

    def run(self):
        try:
            mods, vk = parse_hotkey(self.hotkey)
        except ValueError as exc:
            self.error = str(exc)
            self.ready.set()
            return
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, ctypes.c_uint, ctypes.c_uint]
        user32.GetMessageW.restype = ctypes.c_int
        if not user32.RegisterHotKey(None, self.hotkey_id, mods | MOD_NOREPEAT, vk):
            self.error = "The hotkey %s is already used by another app." % self.hotkey
            self.ready.set()
            return
        try:
            self.ready.set()
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                    try:
                        self.callback()
                    except Exception:
                        traceback.print_exc()
        finally:
            user32.UnregisterHotKey(None, self.hotkey_id)

    def stop(self):
        try:
            if self.ident:
                user32.PostThreadMessageW(self.ident, WM_QUIT, 0, 0)
        except Exception:
            pass
