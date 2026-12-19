"""Mouse and keyboard control through the Windows SendInput API."""

import ctypes
import json
import os
import subprocess
import tempfile
import time
from ctypes import wintypes

from .hotkey import _KEYS
from .screen import virtual_screen

user32 = ctypes.windll.user32
ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004

_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_MIDDLEDOWN = 0x0020
_MOUSEEVENTF_MIDDLEUP = 0x0040
_MOUSEEVENTF_WHEEL = 0x0800
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_VIRTUALDESK = 0x4000

_EXTRA_VK = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "windows": 0x5B,
    "plus": 0xBB,
}

_EXTRA_KEYS = {
    "volumeup": 0xAF,
    "volumedown": 0xAE,
    "volumemute": 0xAD,
    "mute": 0xAD,
    "playpause": 0xB3,
    "mediaplaypause": 0xB3,
    "nexttrack": 0xB0,
    "prevtrack": 0xB1,
    "stopmedia": 0xB2,
}


def _mouse_input(dx=0, dy=0, data=0, flags=0):
    return _INPUT(type=_INPUT_MOUSE, union=_INPUTUNION(mi=_MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)))


def _key_input(vk=0, scan=0, flags=0):
    return _INPUT(type=_INPUT_KEYBOARD, union=_INPUTUNION(ki=_KEYBDINPUT(vk, scan, flags, 0, 0)))


def _send(inputs):
    count = len(inputs)
    array = (_INPUT * count)(*inputs)
    user32.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = ctypes.c_uint
    sent = user32.SendInput(count, array, ctypes.sizeof(_INPUT))
    return sent


def move_to(x, y):
    """Move the mouse pointer to real screen pixels (x, y)."""
    vx, vy, vw, vh = virtual_screen()
    x = max(vx, min(vx + vw - 1, float(x)))
    y = max(vy, min(vy + vh - 1, float(y)))
    nx = int(round((x - vx) * 65535.0 / max(1, vw - 1)))
    ny = int(round((y - vy) * 65535.0 / max(1, vh - 1)))
    _send([_mouse_input(nx, ny, flags=_MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK)])
    time.sleep(0.03)


def click(x=None, y=None, button="left", double=False):
    """Click at (x, y), or where the cursor is when x or y is None."""
    if x is not None and y is not None:
        move_to(x, y)
        time.sleep(0.05)
    button = (button or "left").strip().lower()
    if button == "right":
        down, up = _MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP
    elif button == "middle":
        down, up = _MOUSEEVENTF_MIDDLEDOWN, _MOUSEEVENTF_MIDDLEUP
    else:
        down, up = _MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP
    for index in range(2 if double else 1):
        _send([_mouse_input(flags=down)])
        time.sleep(0.04)
        _send([_mouse_input(flags=up)])
        if double and index == 0:
            time.sleep(0.08)
    time.sleep(0.05)


def drag(x1, y1, x2, y2, duration=0.5, button="left"):
    """Press the mouse at (x1, y1), drag to (x2, y2), then release."""
    x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
    try:
        duration = max(0.1, min(5.0, float(duration or 0.5)))
    except (TypeError, ValueError):
        duration = 0.5
    button = (button or "left").strip().lower()
    if button == "right":
        down, up = _MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP
    elif button == "middle":
        down, up = _MOUSEEVENTF_MIDDLEDOWN, _MOUSEEVENTF_MIDDLEUP
    else:
        down, up = _MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP
    move_to(x1, y1)
    time.sleep(0.08)
    _send([_mouse_input(flags=down)])
    steps = 12
    try:
        for index in range(1, steps + 1):
            t = index / float(steps)
            move_to(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            time.sleep(max(0.01, min(0.08, duration / steps)))
    finally:
        _send([_mouse_input(flags=up)])
    time.sleep(0.05)


def scroll(amount, x=None, y=None):
    """Scroll the wheel. Positive amount scrolls up."""
    if x is not None and y is not None:
        move_to(x, y)
        time.sleep(0.05)
    try:
        clicks = float(amount)
    except (TypeError, ValueError):
        clicks = 3
    clicks = max(-30.0, min(30.0, clicks))
    _send([_mouse_input(data=int(round(clicks * 120)), flags=_MOUSEEVENTF_WHEEL)])
    time.sleep(0.05)


def parse_combo(combo):
    """Turn 'ctrl+shift+s' into a list of virtual key codes."""
    tokens = [t.strip().lower() for t in str(combo or "").split("+") if t.strip()]
    if not tokens:
        raise ValueError("No keys were given. Use something like ctrl+s or enter.")
    codes = []
    for token in tokens:
        if token in _EXTRA_VK:
            codes.append(_EXTRA_VK[token])
        elif token in _EXTRA_KEYS:
            codes.append(_EXTRA_KEYS[token])
        elif token in _KEYS:
            codes.append(_KEYS[token])
        else:
            raise ValueError("I do not know the key '%s'. Use a name like ctrl+s, enter, tab or f5." % token)
    return codes


def press_key(combo, hold=0.0):
    """Press a key or a key combo such as 'ctrl+s' or 'alt+tab'. hold keeps keys down for seconds (for games)."""
    codes = parse_combo(combo)
    try:
        hold = max(0.0, min(5.0, float(hold or 0.0)))
    except (TypeError, ValueError):
        hold = 0.0
    user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint, ULONG_PTR]
    for code in codes:
        user32.keybd_event(code, 0, 0, 0)
        time.sleep(0.02)
    if hold:
        time.sleep(hold)
    for code in reversed(codes):
        user32.keybd_event(code, 0, _KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
    time.sleep(0.05)


def type_text(text):
    """Type text into the app that has the keyboard focus."""
    data = str(text or "").encode("utf-16-le")
    for index in range(0, len(data), 2):
        code = data[index] | (data[index + 1] << 8)
        if code == 13:
            continue
        if code == 10:
            press_key("enter")
            continue
        if code == 9:
            press_key("tab")
            continue
        _send([_key_input(scan=code, flags=_KEYEVENTF_UNICODE), _key_input(scan=code, flags=_KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP)])
        if index % 40 == 0:
            time.sleep(0.004)
    time.sleep(0.05)


# --- clipboard ---------------------------------------------------------

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_GMEM_ZEROINIT = 0x0040


def _open_clipboard():
    for _ in range(10):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    return False


def get_clipboard():
    """Return the text on the Windows clipboard, or an empty string."""
    kernel32 = ctypes.windll.kernel32
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not _open_clipboard():
        return ""
    try:
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_clipboard(text):
    """Put text on the Windows clipboard."""
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.EmptyClipboard.argtypes = []
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    data = (str(text or "") + "\0").encode("utf-16-le")
    handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE | _GMEM_ZEROINIT, len(data))
    if not handle:
        raise RuntimeError("Could not set the clipboard.")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        kernel32.GlobalFree(handle)
        raise RuntimeError("Could not set the clipboard.")
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not _open_clipboard():
        kernel32.GlobalFree(handle)
        raise RuntimeError("The clipboard is busy. Try again.")
    try:
        user32.EmptyClipboard()
        user32.SetClipboardData(_CF_UNICODETEXT, handle)
    finally:
        user32.CloseClipboard()


# --- windows -----------------------------------------------------------

_WINDOW_API_READY = False


def _window_api():
    global _WINDOW_API_READY
    if _WINDOW_API_READY:
        return
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.IsWindow.argtypes = [ctypes.c_void_p]
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t]
    _WINDOW_API_READY = True


def foreground_window():
    """Handle of the window that has the keyboard focus."""
    try:
        _window_api()
        return int(user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def focus_window_handle(hwnd):
    """Bring a window to the front by its handle."""
    try:
        _window_api()
        hwnd = int(hwnd or 0)
        if not hwnd or not user32.IsWindow(hwnd):
            return False
        user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, _KEYEVENTF_KEYUP, 0)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        return int(user32.GetForegroundWindow() or 0) == hwnd
    except Exception:
        return False


def list_windows():
    """Return [(hwnd, title)] for visible windows with a title."""
    result = []
    try:
        _window_api()
        EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd, _lparam):
            try:
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buf, length + 1)
                        title = buf.value.strip()
                        if title and title != "Clicker":
                            result.append((int(hwnd), title))
            except Exception:
                pass
            return True

        user32.EnumWindows.argtypes = [EnumProc, ctypes.c_void_p]
        user32.EnumWindows(EnumProc(callback), None)
    except Exception:
        pass
    return result


def close_window_handle(hwnd):
    try:
        _window_api()
        hwnd = int(hwnd or 0)
        if hwnd and user32.IsWindow(hwnd):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            return True
    except Exception:
        pass
    return False


def lock_screen():
    try:
        return bool(user32.LockWorkStation())
    except Exception:
        return False


_UI_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::RootElement
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$fg = [System.Windows.Automation.AutomationElement]::FocusedElement
if ($fg -eq $null) { exit 0 }
$win = $fg
$sr = $root.Current.BoundingRectangle
for ($i = 0; $i -lt 12; $i++) {
  $p = $walker.GetParent($win)
  if ($p -eq $null) { break }
  $pr = $p.Current.BoundingRectangle
  if ($pr.Width -ge $sr.Width - 2 -and $pr.Height -ge $sr.Height - 2) { break }
  $win = $p
}
$wr = $win.Current.BoundingRectangle
$types = @('Button','Hyperlink','Edit','MenuItem','TabItem','CheckBox','RadioButton','ComboBox','ListItem','SplitButton')
$all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$list = New-Object System.Collections.ArrayList
$count = 0
foreach ($el in $all) {
  $count++
  if ($count -gt 3000) { break }
  $ct = $el.Current.ControlType.ProgrammaticName -replace '^ControlType\.', ''
  if ($types -notcontains $ct) { continue }
  if ($el.Current.IsOffscreen) { continue }
  $name = $el.Current.Name
  if ([string]::IsNullOrWhiteSpace($name)) { continue }
  $r = $el.Current.BoundingRectangle
  if ($r.IsEmpty -or $r.Width -lt 8 -or $r.Height -lt 8) { continue }
  if ($r.Right -lt $wr.Left -or $r.Left -gt $wr.Right -or $r.Bottom -lt $wr.Top -or $r.Top -gt $wr.Bottom) { continue }
  [void]$list.Add([pscustomobject]@{name=$name; type=$ct; x=[math]::Round($r.Left); y=[math]::Round($r.Top); w=[math]::Round($r.Width); h=[math]::Round($r.Height)})
  if ($list.Count -ge 80) { break }
}
if ($list.Count -gt 0) { $list | ConvertTo-Json -Compress }
"""


def list_controls(limit=40, timeout=15):
    """Read clickable controls of the active window (Windows UI Automation). Returns dicts in screen pixels."""
    handle = None
    try:
        handle, path = tempfile.mkstemp(prefix="clicker_ui_", suffix=".ps1")
        os.write(handle, _UI_SCRIPT.encode("utf-8"))
        os.close(handle)
        handle = None
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path],
            capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
        raw = (res.stdout or "").strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        out = []
        for item in data:
            try:
                name = str(item.get("name", "")).strip()
                w = float(item.get("w", 0))
                h = float(item.get("h", 0))
                x = float(item.get("x", 0))
                y = float(item.get("y", 0))
            except Exception:
                continue
            if not name or w < 8 or h < 8:
                continue
            out.append({"name": name[:60], "type": str(item.get("type", "Control")),
                        "x": x + w / 2.0, "y": y + h / 2.0, "w": w, "h": h})
        out.sort(key=lambda c: (round(c["y"] / 34.0), c["x"]))
        seen = set()
        unique = []
        for c in out:
            key = (c["name"].lower(), round(c["x"] / 12.0), round(c["y"] / 12.0))
            if key in seen:
                continue
            seen.add(key)
            unique.append(c)
        return unique[:limit]
    except Exception:
        return []
    finally:
        if handle is not None:
            try:
                os.close(handle)
            except OSError:
                pass
        try:
            if "path" in locals():
                os.remove(path)
        except OSError:
            pass


# --- Background mode (Freefall-style accessibility actions without moving the pointer) ---

def _run_powershell(script, timeout=10, extra_env=None):
    env = os.environ.copy()
    if extra_env:
        env.update({str(k): str(v) for k, v in extra_env.items()})
    kwargs = {"capture_output": True, "text": True, "timeout": timeout, "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], **kwargs)
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except Exception as exc:
        return 1, str(exc), ""


def _first_line(text, limit=160):
    for line in str(text or "").splitlines():
        line = line.strip()
        if line:
            return line[:limit]
    return ""


_BG_PRELUDE = (
    "Add-Type -AssemblyName WindowsBase; Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes; "
    "$ErrorActionPreference = 'Stop'; "
)
_BG_NATIVE = r'''Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class ClickerNative {
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X; public int Y; }
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int left, top, right, bottom; }
  [StructLayout(LayoutKind.Sequential)] public struct GUITHREADINFO { public int cbSize; public uint flags; public IntPtr hwndActive; public IntPtr hwndFocus; public IntPtr hwndCapture; public IntPtr hwndMenuOwner; public IntPtr hwndMoveSize; public IntPtr hwndCaret; public RECT rcCaret; }
  [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT pt);
  [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr hwnd, uint flags);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool attach);
  [DllImport("user32.dll")] public static extern IntPtr SetFocus(IntPtr hwnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr hwnd, StringBuilder sb, int max);
  [DllImport("user32.dll")] public static extern bool GetGUIThreadInfo(uint idThread, ref GUITHREADINFO info);
  [DllImport("user32.dll", EntryPoint="SendMessageW")] public static extern IntPtr SendMessageInt(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
  [DllImport("user32.dll", EntryPoint="SendMessageW", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageStr(IntPtr hwnd, uint msg, IntPtr wParam, string lParam);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
}
"@'''


def background_click(x, y):
    """Press, toggle, expand or focus the control at (x, y) through UI Automation without moving the mouse."""
    if os.name != "nt":
        return False, "Background mode uses Windows UI Automation and works on Windows only."
    script = _BG_PRELUDE + "\n" + _BG_NATIVE + "\n" + r'''
$x = %d
$y = %d
function Test-BgActionable($e) {
  $p = $null
  foreach ($pat in @([System.Windows.Automation.InvokePattern]::Pattern, [System.Windows.Automation.TogglePattern]::Pattern, [System.Windows.Automation.SelectionItemPattern]::Pattern, [System.Windows.Automation.ExpandCollapsePattern]::Pattern)) {
    try { if ($e.TryGetCurrentPattern($pat, [ref]$p)) { return $true } } catch {}
  }
  try {
    $ct = $e.Current.ControlType.ProgrammaticName
    if ($e.Current.IsKeyboardFocusable -and ($ct -match 'Edit|Document|ComboBox|Spinner|Slider')) { return $true }
  } catch {}
  return $false
}
$pt = New-Object System.Windows.Point($x,$y)
$el = [System.Windows.Automation.AutomationElement]::FromPoint($pt)
if ($null -eq $el) { Write-Output 'NOELEMENT'; exit 2 }
if (-not (Test-BgActionable $el)) {
  try {
    $npt = New-Object ClickerNative+POINT
    $npt.X = $x
    $npt.Y = $y
    $hwnd = [ClickerNative]::WindowFromPoint($npt)
    $rootHwnd = [ClickerNative]::GetAncestor($hwnd, 2)
    if ($rootHwnd -ne [IntPtr]::Zero) {
      $root = [System.Windows.Automation.AutomationElement]::FromHandle($rootHwnd)
      $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
      $best = $null
      $bestArea = [double]::MaxValue
      foreach ($e in $all) {
        $r = $e.Current.BoundingRectangle
        if ($r.IsEmpty -or $r.Width -le 0 -or $r.Height -le 0) { continue }
        if ($x -lt $r.X -or $x -gt ($r.X + $r.Width) -or $y -lt $r.Y -or $y -gt ($r.Y + $r.Height)) { continue }
        if (Test-BgActionable $e) {
          $area = $r.Width * $r.Height
          if ($area -lt $bestArea) { $best = $e; $bestArea = $area }
        }
      }
      if ($null -ne $best) { $el = $best }
    }
  } catch {}
}
$p = $null
if ($el.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern,[ref]$p) -and $el.Current.ControlType.ProgrammaticName -eq 'ControlType.MenuItem') {
  if ($p.Current.ExpandCollapseState -eq [System.Windows.Automation.ExpandCollapseState]::Collapsed) { $p.Expand() } else { $p.Collapse() }
  Write-Output 'OK expand'
  exit 0
}
if ($el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$p)) { $p.Invoke(); Write-Output 'OK invoke'; exit 0 }
if ($el.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$p)) { $p.Toggle(); Write-Output 'OK toggle'; exit 0 }
if ($el.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$p)) { $p.Select(); Write-Output 'OK select'; exit 0 }
if ($el.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern,[ref]$p)) {
  if ($p.Current.ExpandCollapseState -eq [System.Windows.Automation.ExpandCollapseState]::Collapsed) { $p.Expand() } else { $p.Collapse() }
  Write-Output 'OK expand'
  exit 0
}
try {
  $ct = $el.Current.ControlType.ProgrammaticName
  if ($el.Current.IsKeyboardFocusable -and ($ct -match 'Edit|Document|ComboBox|Spinner|Slider')) { $el.SetFocus(); Write-Output 'OK focus field'; exit 0 }
} catch {}
try {
  $npt2 = New-Object ClickerNative+POINT
  $npt2.X = $x
  $npt2.Y = $y
  $ah = [ClickerNative]::WindowFromPoint($npt2)
  if ($ah -ne [IntPtr]::Zero) {
    $sb = New-Object System.Text.StringBuilder 128
    [ClickerNative]::GetClassNameW($ah, $sb, 128) | Out-Null
    $cls = $sb.ToString()
    if ($cls -match '^(Button|CCPushButton)$') {
      [ClickerNative]::PostMessage($ah, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null
      Write-Output 'OK native button'
      exit 0
    }
    if ($cls -match '^(Edit|RichEdit|ComboBox)') {
      $fg = [ClickerNative]::GetForegroundWindow()
      $fgPid = [uint32]0
      $fgThread = [ClickerNative]::GetWindowThreadProcessId($fg, [ref]$fgPid)
      $curThread = [ClickerNative]::GetCurrentThreadId()
      [ClickerNative]::AttachThreadInput($curThread, $fgThread, $true) | Out-Null
      [ClickerNative]::SetFocus($ah) | Out-Null
      [ClickerNative]::AttachThreadInput($curThread, $fgThread, $false) | Out-Null
      Write-Output 'OK focus field'
      exit 0
    }
  }
} catch {}
Write-Output 'NOPATTERN'
exit 3
''' % (int(round(float(x))), int(round(float(y))))
    code, out, err = _run_powershell(script, timeout=10)
    out = out.splitlines()[-1].strip() if out else ""
    if code == 0 and out.startswith("OK"):
        action = out[3:].strip() or "action"
        if action == "focus field":
            return True, "Background click focused the field through Windows accessibility without moving the pointer. Background typing can go into it now."
        return True, "Background click pressed the control through Windows accessibility (%s) without moving the pointer." % action
    if code == 3:
        return False, ("Background mode found the control but it has no accessibility press action. "
                       "It did not move the pointer. Switch to Drive mode to click it with the mouse.")
    if code == 2:
        return False, "Background mode could not find a control there. Switch to Drive mode for this click."
    detail = _first_line(err)
    return False, ("Background mode could not press the control there%s. It did not move the pointer. "
                   "Switch to Drive mode for this click." % ((" (%s)" % detail) if detail else ""))


def background_type_text(text):
    """Set text on the focused control through UI Automation without moving the pointer or sending keys."""
    if os.name != "nt":
        return False, "Background mode uses Windows UI Automation and works on Windows only."
    script = _BG_PRELUDE + "\n" + _BG_NATIVE + "\n" + r'''
try {
  $fg = [ClickerNative]::GetForegroundWindow()
  $fgPid = [uint32]0
  $fgThread = [ClickerNative]::GetWindowThreadProcessId($fg, [ref]$fgPid)
  $gui = New-Object ClickerNative+GUITHREADINFO
  $gui.cbSize = [System.Runtime.InteropServices.Marshal]::SizeOf([type][ClickerNative+GUITHREADINFO])
  $got = [ClickerNative]::GetGUIThreadInfo($fgThread, [ref]$gui)
  $h = [IntPtr]::Zero
  if ($got) { $h = $gui.hwndFocus }
  if ($h -ne [IntPtr]::Zero -and $h -ne $fg) {
    $sb = New-Object System.Text.StringBuilder 128
    [ClickerNative]::GetClassNameW($h, $sb, 128) | Out-Null
    $cls = $sb.ToString()
    if ($cls -eq 'Edit' -or $cls -eq 'ComboBox') {
      [ClickerNative]::SendMessageInt($h, 0x00B1, [IntPtr]::Zero, [IntPtr](-1)) | Out-Null
      $txt = [string]$env:CLICKER_BG_TEXT
      for ($c = 0; $c -lt $txt.Length; $c++) {
        $code = [int][char]$txt[$c]
        if ($code -eq 10) { $code = 13 }
        [ClickerNative]::SendMessageInt($h, 0x0102, [IntPtr]$code, [IntPtr]1) | Out-Null
      }
      Write-Output 'OK native type'
      exit 0
    }
    if ($cls -match '^(RichEdit|Scintilla)') {
      [ClickerNative]::SendMessageStr($h, 0x000C, [IntPtr]::Zero, [string]$env:CLICKER_BG_TEXT) | Out-Null
      Write-Output 'OK native value'
      exit 0
    }
  }
} catch {}
$el = [System.Windows.Automation.AutomationElement]::FocusedElement
$p = $null
$cur = $el
if ($null -ne $cur) {
  for ($i = 0; $i -lt 4 -and $null -ne $cur; $i++) {
    try {
      if ($cur.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$p)) {
        $p.SetValue([string]$env:CLICKER_BG_TEXT)
        Write-Output 'OK value'
        exit 0
      }
    } catch {}
    try { $cur = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($cur) } catch { $cur = $null }
  }
}
if ($null -eq $el) { Write-Output 'NOELEMENT'; exit 2 }
Write-Output 'NOPATTERN'
exit 3
'''
    code, out, err = _run_powershell(script, timeout=10, extra_env={"CLICKER_BG_TEXT": str(text or "")})
    out = out.splitlines()[-1].strip() if out else ""
    if code == 0 and out.startswith("OK"):
        return True, "Background mode put the text into the focused field through Windows accessibility without moving the pointer."
    if code == 3:
        return False, ("Background mode could not set text in the focused control because it has no accessibility value pattern. "
                       "It did not type anything. Switch to Drive mode to type with the keyboard.")
    if code == 2:
        return False, "Background mode could not find the focused text field. Switch to Drive mode to type."
    detail = _first_line(err)
    return False, ("Background mode could not put text into the focused field%s. It did not type anything. "
                   "Switch to Drive mode to type." % ((" (%s)" % detail) if detail else ""))
