"""Bluetooth headphones: list paired headsets and ask Windows to connect or disconnect them.

Works for Bluetooth audio devices that are already paired with Windows. It uses the
same audio-driver request as the Windows Connect button (KSPROPSETID_BtAudio).
A brand-new headset must be paired once in Windows Settings; Windows keeps that list.
"""

import ctypes
import ctypes.wintypes as wt
import os
import re
import time
import winreg

_KSCATEGORY_AUDIO_DEVICE = "{6994ad04-93ef-11d0-a3cc-00a0c9223196}"
_DEVICE_CLASSES = r"SYSTEM\CurrentControlSet\Control\DeviceClasses"
_ENUM = r"SYSTEM\CurrentControlSet\Enum"

_KSPROPERTY_ONESHOT_RECONNECT = 0
_KSPROPERTY_ONESHOT_DISCONNECT = 1
_KSPROPERTY_TYPE_GET = 0x00000001
_IOCTL_KS_PROPERTY = 0x002F0003
_GENERIC_READ_WRITE = 0x80000000 | 0x40000000
_SHARE_READ_WRITE = 0x1 | 0x2
_OPEN_EXISTING = 3

_AUDIO_VIDEO_MAJOR_CLASS = 0x04


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _KSPROPERTY(ctypes.Structure):
    _fields_ = [("Set", _GUID), ("Id", wt.ULONG), ("Flags", wt.ULONG)]


def _make_guid(d1, d2, d3, d4):
    guid = _GUID()
    guid.Data1 = d1
    guid.Data2 = d2
    guid.Data3 = d3
    guid.Data4 = (ctypes.c_ubyte * 8)(*d4)
    return guid


_KSPROPSETID_BT_AUDIO = _make_guid(0x7FA06C40, 0xB8F6, 0x4C7E, b"\x85\x56\xe8\xc3\x3a\x12\xe5\x4d")


class _SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", wt.WORD), ("wMonth", wt.WORD), ("wDayOfWeek", wt.WORD), ("wDay", wt.WORD),
        ("wHour", wt.WORD), ("wMinute", wt.WORD), ("wSecond", wt.WORD), ("wMilliseconds", wt.WORD),
    ]


class _BLUETOOTH_ADDRESS(ctypes.Union):
    _fields_ = [("ullLong", ctypes.c_ulonglong), ("rgBytes", ctypes.c_ubyte * 6)]


class _BLUETOOTH_DEVICE_INFO(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD), ("Address", _BLUETOOTH_ADDRESS), ("ulClassofDevice", wt.ULONG),
        ("fConnected", wt.BOOL), ("fRemembered", wt.BOOL), ("fAuthenticated", wt.BOOL),
        ("stLastSeen", _SYSTEMTIME), ("stLastUsed", _SYSTEMTIME), ("szName", ctypes.c_wchar * 248),
    ]


class _BLUETOOTH_DEVICE_SEARCH_PARAMS(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD), ("fReturnAuthenticated", wt.BOOL), ("fReturnRemembered", wt.BOOL),
        ("fReturnUnknown", wt.BOOL), ("fReturnConnected", wt.BOOL), ("fIssueInquiry", wt.BOOL),
        ("cTimeoutMultiplier", ctypes.c_ubyte), ("hRadio", ctypes.c_void_p),
    ]


def filter_path(key_name, suffix):
    """Turn a DeviceClasses key name like ##?#BTHENUM#... into an openable KS path."""
    name = str(key_name or "")
    if name.startswith("##?#"):
        name = name[4:]
    return "\\\\?\\" + name + suffix


def mac_from_path(path):
    """Read the 12 hex digit Bluetooth address from a BTHENUM filter path."""
    match = re.search(r"&0&([0-9A-Fa-f]{12})(?:_|$)", str(path or ""))
    if not match:
        match = re.search(r"([0-9A-Fa-f]{12})_C", str(path or ""))
    return match.group(1).upper() if match else ""


def base_name(name):
    """Shorten names like 'V60044BT Hands-Free' or 'JBL Stereo' to the headset name."""
    text = str(name or "").strip()
    cleaned = re.sub(r"\s+(Hands-Free.*|Stereo|A2DP.*|HFP.*)$", "", text, flags=re.IGNORECASE).strip()
    return cleaned or text


def _reg_value(path, value_name):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            value, _kind = winreg.QueryValueEx(key, value_name)
            return value
    except OSError:
        return None


def _reg_subkeys(path):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            names = []
            index = 0
            while True:
                try:
                    names.append(winreg.EnumKey(key, index))
                except OSError:
                    break
                index += 1
            return names
    except OSError:
        return []


def _friendly_name(device_instance):
    instance = str(device_instance or "").strip()
    if not instance:
        return ""
    path = _ENUM + "\\" + instance
    value = _reg_value(path, "FriendlyName") or _reg_value(path, "DeviceDesc") or ""
    value = str(value).strip()
    if value.startswith("@"):
        # A resource string like @bth.inf,%name%;12. Fall back to the readable tail.
        tail = value.rsplit(";", 1)[-1].strip()
        value = tail or ""
    return value


def audio_filters():
    """List installed Bluetooth audio filter paths with a readable headset name."""
    found = []
    base = _DEVICE_CLASSES + "\\" + _KSCATEGORY_AUDIO_DEVICE
    for key_name in _reg_subkeys(base):
        lower = key_name.lower()
        if "bthenum#" not in lower and "bthhfenum#" not in lower:
            continue
        key_path = base + "\\" + key_name
        instance = str(_reg_value(key_path, "DeviceInstance") or "").strip()
        readable = _friendly_name(instance)
        subkeys = [s.lower() for s in _reg_subkeys(key_path)]
        if "#wave" in subkeys or "bthhfenum#" in lower:
            suffix = "\\Wave"
            profile = "hands-free"
        else:
            suffix = "\\src"
            profile = "stereo"
        path = filter_path(key_name, suffix)
        name = base_name(readable) or ("Bluetooth headset" if profile == "hands-free" else "Bluetooth headphones")
        found.append({
            "path": path, "name": name, "filter_name": readable or name,
            "mac": mac_from_path(key_name), "profile": profile,
        })
    # A2DP stereo first so a single connect request prefers good music sound.
    found.sort(key=lambda item: 0 if item["profile"] == "stereo" else 1)
    return found


def paired_devices():
    """Return paired Bluetooth devices using the Windows Bluetooth API."""
    try:
        dll = ctypes.WinDLL("BluetoothApis.dll", use_last_error=True)
        dll.BluetoothFindFirstDevice.argtypes = [
            ctypes.POINTER(_BLUETOOTH_DEVICE_SEARCH_PARAMS), ctypes.POINTER(_BLUETOOTH_DEVICE_INFO)]
        dll.BluetoothFindFirstDevice.restype = ctypes.c_void_p
        dll.BluetoothFindNextDevice.argtypes = [ctypes.c_void_p, ctypes.POINTER(_BLUETOOTH_DEVICE_INFO)]
        dll.BluetoothFindNextDevice.restype = wt.BOOL
        dll.BluetoothFindDeviceClose.argtypes = [ctypes.c_void_p]
    except Exception:
        return []
    params = _BLUETOOTH_DEVICE_SEARCH_PARAMS()
    params.dwSize = ctypes.sizeof(_BLUETOOTH_DEVICE_SEARCH_PARAMS)
    params.fReturnAuthenticated = True
    params.fReturnRemembered = True
    params.fReturnConnected = True
    info = _BLUETOOTH_DEVICE_INFO()
    info.dwSize = ctypes.sizeof(_BLUETOOTH_DEVICE_INFO)
    out = []
    handle = None
    try:
        handle = dll.BluetoothFindFirstDevice(ctypes.byref(params), ctypes.byref(info))
        while handle:
            name = (info.szName or "").strip()
            mac = ":".join("%02X" % b for b in reversed(info.Address.rgBytes[:6]))
            major = (int(info.ulClassofDevice) >> 8) & 0x1F
            if name:
                out.append({
                    "name": name, "mac": mac, "connected": bool(info.fConnected),
                    "remembered": bool(info.fRemembered), "audio": major == _AUDIO_VIDEO_MAJOR_CLASS,
                })
            info = _BLUETOOTH_DEVICE_INFO()
            info.dwSize = ctypes.sizeof(_BLUETOOTH_DEVICE_INFO)
            if not dll.BluetoothFindNextDevice(handle, ctypes.byref(info)):
                break
    except Exception:
        pass
    finally:
        if handle:
            try:
                dll.BluetoothFindDeviceClose(handle)
            except Exception:
                pass
    return out


def list_headphones():
    """Return paired Bluetooth headphones/speakers with filters and connection state."""
    groups = {}
    for item in audio_filters():
        key = item["name"].lower()
        group = groups.setdefault(key, {
            "name": item["name"], "mac": item["mac"], "connected": False, "paired": False,
            "filters": [], "profiles": [],
        })
        if item["path"] not in group["filters"]:
            group["filters"].append(item["path"])
        if item["profile"] not in group["profiles"]:
            group["profiles"].append(item["profile"])
        if item["mac"] and not group.get("mac"):
            group["mac"] = item["mac"]
    for device in paired_devices():
        name_lower = device["name"].lower()
        match = None
        for group in groups.values():
            if device["mac"] and group.get("mac") == device["mac"]:
                match = group
                break
            gname = group["name"].lower()
            if gname == name_lower or gname in name_lower or name_lower in gname:
                match = group
                break
        if match is None:
            if not device["audio"] and not device["name"].lower().startswith(("head", "ear", "bud", "speaker")):
                continue
            match = groups.setdefault(name_lower, {
                "name": device["name"], "mac": device["mac"], "connected": False, "paired": False,
                "filters": [], "profiles": [],
            })
        match["paired"] = True
        match["connected"] = bool(device["connected"])
        if device["name"] and len(device["name"]) < len(match["name"]):
            match["name"] = device["name"]
        if device["mac"]:
            match["mac"] = device["mac"]
    # Drop generic "Bluetooth headset" leftovers that are not paired and have no real name.
    result = [g for g in groups.values() if g["filters"] or g["paired"]]
    result.sort(key=lambda g: (not g["connected"], g["name"].lower()))
    return result


def default_audio_names():
    """Names of the default Windows speaker and microphone, used for voice."""
    out_name, in_name = "", ""
    try:
        import sounddevice as sd
        out = sd.query_devices(kind="output")
        out_name = str(out.get("name", "")).strip()
    except Exception:
        pass
    try:
        import sounddevice as sd
        inp = sd.query_devices(kind="input")
        in_name = str(inp.get("name", "")).strip()
    except Exception:
        pass
    return out_name, in_name


def describe_headphones(devices=None):
    devices = list_headphones() if devices is None else devices
    out_name, in_name = default_audio_names()
    lines = []
    if not devices:
        lines.append("No paired Bluetooth headphones or speakers were found.")
        lines.append("Pair the headphones once in Windows Settings > Bluetooth & devices > Add device. Then ask Clicker again.")
    else:
        lines.append("Bluetooth headphones and speakers:")
        for item in devices:
            state = "connected" if item.get("connected") else "not connected"
            profiles = ", ".join(item.get("profiles") or []) or "no audio driver yet"
            extra = ("  MAC " + item["mac"]) if item.get("mac") else ""
            lines.append("- %s: %s (%s)%s" % (item.get("name", "Headphones"), state, profiles, extra))
        lines.append("Clicker can connect any of these that are paired and turned on. Ask: connect my <name> headphones.")
    if out_name or in_name:
        lines.append("Windows default speaker now: %s" % (out_name or "none"))
        lines.append("Windows default microphone now: %s" % (in_name or "none"))
    return "\n".join(lines)


def _find(query):
    devices = list_headphones()
    wanted = " ".join(str(query or "").split()).lower()
    if wanted:
        compact = re.sub(r"[^a-z0-9]", "", wanted)
        for item in devices:
            name = item.get("name", "").lower()
            mac = item.get("mac", "").lower().replace(":", "")
            if (len(compact) >= 3 and (compact in re.sub(r"[^a-z0-9]", "", name) or compact in mac)) \
                    or (name and (name in wanted or wanted in name)):
                return item, devices
        return None, devices
    if len(devices) == 1:
        return devices[0], devices
    for item in devices:
        if item.get("connected"):
            return item, devices
    return None, devices


def ks_oneshot(filter_path_value, connect=True):
    """Ask the audio driver to connect or disconnect a Bluetooth audio filter."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
        kernel32.CreateFileW.restype = wt.HANDLE
        kernel32.DeviceIoControl.argtypes = [
            wt.HANDLE, wt.DWORD, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, wt.DWORD,
            ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
        kernel32.DeviceIoControl.restype = wt.BOOL
        kernel32.CloseHandle.argtypes = [wt.HANDLE]
        handle = kernel32.CreateFileW(
            filter_path_value, _GENERIC_READ_WRITE, _SHARE_READ_WRITE, None, _OPEN_EXISTING, 0, None)
        invalid = wt.HANDLE(-1).value
        if not handle or handle == invalid:
            return False
        try:
            prop = _KSPROPERTY()
            prop.Set = _KSPROPSETID_BT_AUDIO
            prop.Id = _KSPROPERTY_ONESHOT_RECONNECT if connect else _KSPROPERTY_ONESHOT_DISCONNECT
            prop.Flags = _KSPROPERTY_TYPE_GET
            returned = wt.DWORD()
            ok = kernel32.DeviceIoControl(
                handle, _IOCTL_KS_PROPERTY, ctypes.byref(prop), ctypes.sizeof(prop), None, 0,
                ctypes.byref(returned), None)
            return bool(ok)
        finally:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass
    except Exception:
        return False


def connect_headphone(query="", wait=6.0):
    """Connect a paired Bluetooth headset. Return (ok, message)."""
    item, devices = _find(query)
    if item is None:
        if not devices:
            return False, ("No paired Bluetooth headphones were found. Pair them once in Windows Settings > "
                           "Bluetooth & devices > Add device, then ask again.")
        if not str(query or "").strip():
            return False, ("More than one Bluetooth headphone is paired and none is connected. "
                           "Tell me the name.\n" + describe_headphones(devices))
        return False, "No paired Bluetooth headphones match '%s'.\n%s" % (query, describe_headphones(devices))
    name = item.get("name", "Headphones")
    if item.get("connected"):
        return True, "%s is already connected." % name
    if not item.get("filters"):
        return False, ("%s is paired, but Windows has no Bluetooth audio connection for it yet. "
                       "Open Windows Settings > Bluetooth & devices, tap %s, tap Connect once, then ask again."
                       % (name, name))
    accepted = [path for path in item["filters"] if ks_oneshot(path, True)]
    if not accepted:
        return False, ("Windows did not accept the connect request for %s. Pair or connect it once in "
                       "Windows Settings > Bluetooth & devices, then try again." % name)
    deadline = time.time() + max(1.0, float(wait or 0.0))
    while time.time() < deadline:
        time.sleep(0.5)
        item, _devices = _find(name)
        if item and item.get("connected"):
            return True, "%s is connected now." % name
    return True, ("Asked Windows to connect %s. It is not connected yet. Make sure the headphones are on and "
                  "near the PC, then ask me to check or connect again." % name)


def disconnect_headphone(query="", wait=5.0):
    """Disconnect a connected Bluetooth headset. Return (ok, message)."""
    item, devices = _find(query)
    if item is None:
        return False, "No paired Bluetooth headphones match that name.\n" + describe_headphones(devices)
    name = item.get("name", "Headphones")
    if not item.get("connected"):
        return True, "%s is not connected." % name
    accepted = [path for path in item["filters"] if ks_oneshot(path, False)]
    if not accepted:
        return False, ("Windows did not accept the disconnect request for %s. Disconnect it in "
                       "Windows Settings > Bluetooth & devices." % name)
    deadline = time.time() + max(1.0, float(wait or 0.0))
    while time.time() < deadline:
        time.sleep(0.5)
        item, _devices = _find(name)
        if item and not item.get("connected"):
            return True, "%s is disconnected." % name
    return True, "Asked Windows to disconnect %s. It may still show connected for a moment." % name


def open_bluetooth_settings():
    """Open the Windows Bluetooth settings page for pairing a new headset."""
    try:
        os.startfile("ms-settings:bluetooth")
        return True, "Opened Windows Bluetooth settings. Pair your headphones there once, then ask Clicker to connect them."
    except Exception as exc:
        return False, "Could not open Bluetooth settings: %s" % exc
