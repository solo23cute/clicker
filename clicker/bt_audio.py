"""Bluetooth headphones: list paired headsets and ask Windows to connect or disconnect them.

Works for Bluetooth audio devices that are already paired with Windows. It uses the
same audio-driver request as the Windows Connect button (KSPROPSETID_BtAudio).
A brand-new headset must be paired once in Windows Settings; Windows keeps that list.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import subprocess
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
        return True, ("Opened Bluetooth settings. To pair a new device: turn Bluetooth on, put the device in "
                      "pairing mode (hold its pairing button until the light blinks fast), click Add device, "
                      "pick the device, and accept the code or PIN on the screen. If the device is already listed, "
                      "choose Remove device first, then Add device again. Windows needs you to approve the pairing "
                      "on screen, so Clicker cannot enter the PIN for you.")
    except Exception as exc:
        return False, "Could not open Bluetooth settings: %s" % exc


# --- Bluetooth checks, radio control and repair helpers ---

_CREATE_NO_WINDOW = 0x08000000
_SERVICES_PS = ("Get-Service bthserv,BluetoothUserService* -ErrorAction SilentlyContinue | "
                "Select-Object Name,@{n='Status';e={[string]$_.Status}},@{n='StartType';e={[string]$_.StartType}} | "
                "ConvertTo-Json -Compress")
_DEVICES_PS = ("Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | ForEach-Object { "
               "$code=$null; try { $code=(Get-PnpDeviceProperty -InstanceId $_.InstanceId "
               "-KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction Stop).Data } catch {}; "
               "[pscustomobject]@{Name=$_.FriendlyName; Status=[string]$_.Status; InstanceId=$_.InstanceId; "
               "Problem=$code; Present=[bool]$_.Present} } | ConvertTo-Json -Compress")
_RADIO_PS_PREFIX = (
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
    "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { "
    "$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
    "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
    "function Await($op, $type) { $task = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op)); "
    "$task.Wait(10000) | Out-Null; if($task.IsCompleted){ $task.Result } }; "
    "[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null; "
    "$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) "
    "([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]]); "
    "$bt = $radios | Where-Object { $_.Kind.ToString() -eq 'Bluetooth' } | Select-Object -First 1; ")


def _run_powershell(script, timeout=30):
    """Run a short read/fix PowerShell script hidden and return (ok, stdout, stderr)."""
    exe = shutil.which("powershell.exe") or shutil.which("powershell")
    if not exe:
        return False, "", "PowerShell was not found."
    try:
        proc = subprocess.run(
            [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0)
        return proc.returncode == 0, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except Exception as exc:
        return False, "", str(exc)


def _json_list(text):
    text = str(text or "").strip()
    if not text:
        return []
    data = None
    try:
        data = json.loads(text)
    except Exception:
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{") or line.startswith("["):
                try:
                    data = json.loads(line)
                    break
                except Exception:
                    continue
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def bluetooth_services():
    """Status of the Windows Bluetooth services (bthserv and per-user services)."""
    ok, out, _err = _run_powershell(_SERVICES_PS, timeout=15)
    if not ok:
        return []
    services = []
    for item in _json_list(out):
        name = str(item.get("Name") or "").strip()
        if name:
            services.append({"name": name, "status": str(item.get("Status") or "").strip(),
                             "start_type": str(item.get("StartType") or "").strip()})
    return services


def start_bluetooth_service(name):
    """Try to start one Bluetooth service. Returns (ok, message)."""
    clean = str(name or "").strip()
    if not re.match(r"^[A-Za-z0-9_\-]+$", clean):
        return False, "Unknown Bluetooth service."
    script = ("try { Start-Service -Name '%s' -ErrorAction Stop; 'ok' } "
              "catch { 'error: ' + $_.Exception.Message }" % clean)
    ok, out, err = _run_powershell(script, timeout=20)
    last = (out.splitlines()[-1].strip() if out else "")
    if ok and last == "ok":
        return True, "Started service %s." % clean
    msg = last or err or out or "Windows refused to start the service."
    if any(word in msg.lower() for word in ("denied", "access", "permission", "administrator")):
        msg += (" This needs administrator rights. Close Clicker, right-click Clicker and choose Run as "
                "administrator, or start the service in Windows Services.")
    return False, "Could not start service %s: %s" % (clean, msg[:240])


def pnp_bluetooth_devices():
    """Windows Bluetooth devices and adapters with status and problem codes."""
    ok, out, _err = _run_powershell(_DEVICES_PS, timeout=20)
    if not ok:
        return []
    out_list = []
    for item in _json_list(out):
        out_list.append({
            "name": str(item.get("Name") or "").strip(),
            "status": str(item.get("Status") or "").strip(),
            "instance_id": str(item.get("InstanceId") or "").strip(),
            "problem": item.get("Problem"),
            "present": bool(item.get("Present", True)),
        })
    return out_list


def _device_has_problem(device):
    if not device or not device.get("present", True):
        return False
    status = str(device.get("status") or "").strip().lower()
    if status and status != "ok":
        return True
    problem = device.get("problem")
    try:
        code = int(problem) if problem is not None and str(problem).strip() != "" else 0
    except (TypeError, ValueError):
        code = 0
    return code not in (0, 22)  # 22 is a normal disabled/unused PnP node


def _adapter_candidates(devices):
    skip = ("enumerator", "protocol", "service", "transport", "profile", "rfcomm", "avrcp", "gatt",
            "generic access", "device information", "hands-free", "headset")
    out = []
    for device in devices or []:
        name = str(device.get("name") or "").strip()
        low = name.lower()
        if not name or not device.get("present", True):
            continue
        if "bluetooth" in low and not any(word in low for word in skip):
            out.append(device)
    return out


def radio_status():
    """Read the Bluetooth radio on/off state through Windows WinRT."""
    script = _RADIO_PS_PREFIX + ("if($null -eq $bt){ 'none' } else { "
                                 "[pscustomobject]@{State=[string]$bt.State; Name=$bt.Name} | ConvertTo-Json -Compress }")
    ok, out, err = _run_powershell(script, timeout=20)
    items = _json_list(out)
    if items:
        state = str(items[0].get("State") or "").strip().lower()
        if state in ("on", "off", "disabled"):
            return {"available": True, "state": state, "name": str(items[0].get("Name") or "Bluetooth"), "error": ""}
    if out.strip() == "none":
        return {"available": False, "state": "none", "name": "", "error": "No Bluetooth radio was found."}
    return {"available": False, "state": "unknown", "name": "",
            "error": (err or out or "Could not read the Bluetooth radio.")[:200]}


def set_bluetooth_radio(on):
    """Turn the Bluetooth radio on or off. Returns (ok, message)."""
    state = "On" if on else "Off"
    script = _RADIO_PS_PREFIX + (
        "if($null -eq $bt){ Write-Output 'NoBluetooth'; exit }; "
        "try { $access = Await ($bt.SetStateAsync([Windows.Devices.Radios.RadioState]::%s)) "
        "([Windows.Devices.Radios.RadioAccessStatus]); [string]$access } catch { 'error: ' + $_.Exception.Message }" % state)
    ok, out, err = _run_powershell(script, timeout=25)
    last = (out.splitlines()[-1].strip() if out else "")
    if last == "Allowed":
        return True, "Bluetooth is %s now." % ("on" if on else "off")
    if last == "NoBluetooth":
        return False, "No Bluetooth radio was found. Check that Bluetooth is on or the adapter is plugged in."
    if "DeniedByUser" in last:
        return False, ("Windows denied radio control. Turn on Settings > Privacy & security > Radios > "
                       "Let apps control radios, or use the Windows Bluetooth toggle.")
    if "DeniedBySystem" in last:
        return False, "Windows policy blocked radio control. Use the Windows Bluetooth toggle or ask your administrator."
    return False, "Could not turn Bluetooth %s: %s" % ("on" if on else "off", (last or err or out or "Windows did not allow it.")[:240])


def toggle_bluetooth_radio():
    """Flip the Bluetooth radio on or off. Returns (ok, message)."""
    status = radio_status()
    state = status.get("state")
    if state == "on":
        return set_bluetooth_radio(False)
    if state == "off":
        return set_bluetooth_radio(True)
    if state == "disabled":
        return False, "Bluetooth is disabled by a hardware switch or Windows policy. Turn it on with the switch or in Settings."
    if state == "none":
        return False, "No Bluetooth radio was found. Check that Bluetooth is on or the adapter is plugged in."
    return False, "Could not read the Bluetooth radio state: %s" % (status.get("error") or "unknown")


def is_admin():
    """True when Clicker can restart devices and services as administrator."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def restart_pnp_device(instance_id):
    """Disable and re-enable one PnP device. Needs administrator rights."""
    clean = str(instance_id or "").strip()
    if not clean or len(clean) > 400:
        return False, "Invalid Bluetooth device id."
    if not is_admin():
        return False, ("Restarting a Bluetooth device needs administrator rights. Close Clicker, right-click Clicker and "
                       "choose Run as administrator (or open Device Manager), then ask me to repair again.")
    quoted = _ps_quote(clean)
    script = ("try { Disable-PnpDevice -InstanceId %s -Confirm:$false -ErrorAction Stop; "
              "Start-Sleep -Milliseconds 900; Enable-PnpDevice -InstanceId %s -Confirm:$false -ErrorAction Stop; "
              "'ok' } catch { 'error: ' + $_.Exception.Message }" % (quoted, quoted))
    ok, out, err = _run_powershell(script, timeout=35)
    last = (out.splitlines()[-1].strip() if out else "")
    if ok and last == "ok":
        return True, "Restarted Bluetooth device."
    return False, "Could not restart the Bluetooth device: %s" % ((last or err or out or "Windows refused.")[:240])


def restart_bluetooth_adapter(devices=None):
    """Restart the Bluetooth adapter by disabling and enabling it. Needs admin."""
    devices = pnp_bluetooth_devices() if devices is None else devices
    candidates = _adapter_candidates(devices)
    if not candidates:
        return False, "No Bluetooth adapter was found to restart."
    ok, msg = restart_pnp_device(candidates[0].get("instance_id"))
    if ok:
        return True, "Restarted the Bluetooth adapter (%s)." % (candidates[0].get("name") or "adapter")
    return False, msg


def _address_from_mac(mac):
    clean = re.sub(r"[^0-9A-Fa-f]", "", str(mac or ""))
    if len(clean) != 12:
        return None
    address = _BLUETOOTH_ADDRESS()
    address.ullLong = int(clean, 16)
    return address


def _remove_bluetooth_address(mac):
    address = _address_from_mac(mac)
    if address is None:
        return False
    try:
        dll = ctypes.WinDLL("BluetoothApis.dll", use_last_error=True)
        dll.BluetoothRemoveDevice.argtypes = [ctypes.POINTER(_BLUETOOTH_ADDRESS)]
        dll.BluetoothRemoveDevice.restype = wt.DWORD
        return int(dll.BluetoothRemoveDevice(ctypes.byref(address))) == 0
    except Exception:
        return False


def forget_bluetooth_device(query):
    """Remove one paired Bluetooth device so it can be paired cleanly again."""
    wanted = str(query or "").strip()
    if not wanted:
        return False, "Tell me the Bluetooth device name to forget, like 'forget my V60044BT Bluetooth device'."
    devices = paired_devices() + list_headphones()
    compact = re.sub(r"[^a-z0-9]", "", wanted.lower())
    match = None
    for device in devices:
        name = str(device.get("name") or "").strip()
        mac = str(device.get("mac") or "").strip()
        low = name.lower()
        compact_name = re.sub(r"[^a-z0-9]", "", low)
        compact_mac = re.sub(r"[^a-z0-9]", "", mac.lower())
        if (compact and (compact == compact_name or compact in compact_name or compact_mac.startswith(compact)
                         or compact in compact_mac)) or (low and (low == wanted.lower() or wanted.lower() in low
                                                                  or low in wanted.lower())):
            match = device
            break
    if match is None:
        names = sorted({str(item.get("name") or "") for item in devices if item.get("name")})
        return False, "No paired Bluetooth device matches '%s'. Paired devices: %s" % (wanted, ", ".join(names) or "none found")
    name = str(match.get("name") or "Bluetooth device")
    mac = str(match.get("mac") or "")
    if not mac:
        return False, "Could not read the Bluetooth address for %s." % name
    if not _remove_bluetooth_address(mac):
        return False, ("Windows did not remove the pairing for %s. Open Settings > Bluetooth & devices, tap the "
                       "three dots next to it and choose Remove device; then pair it again." % name)
    return True, ("Forgot %s. Open Bluetooth settings, put the device in pairing mode, then click Add device "
                  "and choose %s. Accept the code or PIN on screen." % (name, name))


def diagnose_bluetooth():
    """Read-only Bluetooth check: services, radio, adapter, errors and paired devices."""
    services = bluetooth_services()
    radio = radio_status()
    devices = pnp_bluetooth_devices()
    paired = paired_devices()
    headsets = list_headphones()
    problems = [item for item in devices if _device_has_problem(item)]
    adapters = _adapter_candidates(devices)
    lines = ["Bluetooth check:"]
    state = str(radio.get("state") or "")
    if state == "on":
        lines.append("- Bluetooth radio: on" + (" (%s)" % radio.get("name") if radio.get("name") else ""))
    elif state == "off":
        lines.append("- Bluetooth radio: OFF. Turn it on to connect or pair.")
    elif state == "disabled":
        lines.append("- Bluetooth radio: disabled by a hardware switch or Windows policy.")
    elif state == "none":
        lines.append("- Bluetooth radio: no Bluetooth hardware was found.")
    else:
        lines.append("- Bluetooth radio: could not read the state (%s)." % (radio.get("error") or "unknown"))
    if services:
        for service in services:
            lines.append("- Service %s: %s" % (service.get("name"), service.get("status") or "unknown"))
        main = next((s for s in services if str(s.get("name")).lower() == "bthserv"), None)
        if main and str(main.get("status")).lower() != "running":
            lines.append("  The Bluetooth Support Service (bthserv) is stopped. Ask me to repair Bluetooth to start it.")
    else:
        lines.append("- Bluetooth services: could not check (PowerShell may be blocked).")
    if adapters:
        lines.append("- Adapter: " + ", ".join(str(a.get("name")) for a in adapters))
    elif devices:
        lines.append("- Adapter: not clearly found in the Bluetooth device list.")
    else:
        lines.append("- Adapter: no Bluetooth devices found. Check that Bluetooth is on or the adapter is plugged in.")
    if problems:
        lines.append("- Windows reports problems with:")
        for item in problems[:6]:
            lines.append("  - %s: %s (problem code %s)" % (item.get("name") or "Bluetooth device",
                                                           item.get("status") or "unknown", item.get("problem")))
    else:
        lines.append("- No Bluetooth device errors reported by Windows.")
    if paired:
        lines.append("- Paired Bluetooth devices:")
        for item in paired[:15]:
            lines.append("  - %s: %s%s" % (item.get("name") or "Device",
                                           "connected" if item.get("connected") else "not connected",
                                           (" (MAC %s)" % item["mac"]) if item.get("mac") else ""))
    else:
        lines.append("- Paired Bluetooth devices: none found (or Windows did not answer).")
    if headsets:
        lines.append("- Headphones and speakers: " + "; ".join(
            "%s: %s" % (item.get("name") or "Headphones", "connected" if item.get("connected") else "not connected")
            for item in headsets))
    lines.append("Ask me to repair Bluetooth to try automatic fixes.")
    return "\n".join(lines)


def repair_bluetooth(query="", wait=6.0):
    """Try safe automatic fixes for Bluetooth pairing and connection issues."""
    target = str(query or "").strip()
    done = []
    needs = []
    services = bluetooth_services()
    if not services:
        done.append("Could not check Bluetooth services (PowerShell may be blocked).")
    else:
        for service in services:
            name = str(service.get("name") or "")
            if str(service.get("status") or "").lower() != "running":
                ok, msg = start_bluetooth_service(name)
                (done if ok else needs).append(msg)
        if all(str(service.get("name") or "").lower() != "bthserv" for service in services):
            ok, msg = start_bluetooth_service("bthserv")
            (done if ok else needs).append(msg)
    radio = radio_status()
    state = str(radio.get("state") or "")
    if state == "off":
        ok, msg = set_bluetooth_radio(True)
        (done if ok else needs).append(msg)
        if ok:
            time.sleep(1.5)
    elif state == "on":
        ok, msg = set_bluetooth_radio(False)
        if ok:
            time.sleep(1.2)
            ok2, msg2 = set_bluetooth_radio(True)
            if ok2:
                done.append("Restarted the Bluetooth radio (off, then on).")
                time.sleep(2.0)
            else:
                needs.append("Turned Bluetooth off to restart it, but could not turn it back on: " + msg2)
        else:
            needs.append("Could not restart the Bluetooth radio: " + msg)
    elif state == "disabled":
        needs.append("Bluetooth is disabled by a hardware switch or Windows policy. Turn it on with the switch or in Settings.")
    elif state == "none":
        needs.append("No Bluetooth hardware was found. Check that a Bluetooth adapter is plugged in or enabled.")
    else:
        done.append("Could not read the Bluetooth radio state, so skipped the radio restart.")
    devices = pnp_bluetooth_devices()
    problems = [item for item in devices if _device_has_problem(item)]
    if problems:
        if is_admin():
            for item in problems[:2]:
                ok, msg = restart_pnp_device(item.get("instance_id"))
                (done if ok else needs).append(msg)
        else:
            needs.append("Windows shows a device error for: %s. Restarting it needs administrator rights: close "
                         "Clicker, right-click it and choose Run as administrator, then ask me to repair again."
                         % ", ".join(str(d.get("name") or "Bluetooth device") for d in problems[:4]))
    else:
        adapters = _adapter_candidates(devices)
        if adapters:
            if is_admin():
                ok, msg = restart_bluetooth_adapter(devices)
                if ok:
                    done.append(msg)
                    time.sleep(2.0)
                else:
                    needs.append(msg)
            else:
                done.append("Bluetooth adapter looks OK. Restarting it needs administrator rights, so I skipped it.")
    headsets = list_headphones()
    if not target and headsets:
        if len(headsets) == 1:
            target = str(headsets[0].get("name") or "")
        else:
            connected = [item for item in headsets if item.get("connected")]
            if connected:
                target = str(connected[0].get("name") or "")
    if target:
        ok, msg = connect_headphone(target, wait=wait)
        if ok and ("connected now" in msg or "already connected" in msg):
            done.append(msg)
        else:
            needs.append(msg)
    elif not headsets:
        done.append("No paired Bluetooth headphones or speakers were found to reconnect.")
    lines = ["Bluetooth repair finished.", "What I did:"]
    if done:
        lines.extend("- " + item for item in done)
    else:
        lines.append("- No automatic fix could be applied.")
    if needs:
        lines.append("Still needs you:")
        lines.extend("- " + item for item in needs)
        lines.append("If it still will not pair: forget the device, put it in pairing mode, then open Bluetooth settings "
                     "and click Add device. Windows needs you to enter the PIN or approve the pairing on screen, so "
                     "Clicker cannot do that part alone. You can say 'forget my <name> Bluetooth device' and then "
                     "'open Bluetooth settings'.")
    else:
        lines.append("Bluetooth looks OK now. If a device still fails, ask me to check again and I will show the next step.")
    return "\n".join(lines)
