"""Windows volume and laptop display brightness controls."""

from __future__ import annotations

import os
import subprocess
import platform
import ctypes


def _volume_endpoint():
    if os.name != "nt":
        raise RuntimeError("System volume control is only available on Windows.")
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    except ImportError as error:
        raise RuntimeError("Exact volume control needs pycaw. Install it with: python -m pip install pycaw") from error
    device = AudioUtilities.GetSpeakers()
    # Current pycaw wraps IMMDevice in AudioDevice and exposes the endpoint
    # interface as a property. Older releases returned the COM device itself.
    try:
        endpoint = device.EndpointVolume
    except AttributeError:
        endpoint = None
    if endpoint is not None:
        return endpoint

    activate = getattr(device, "Activate", None) or getattr(device, "activate", None)
    if activate is None:
        raise RuntimeError("pycaw did not expose the Windows audio endpoint volume interface.")
    interface = activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def get_volume() -> int:
    return round(_volume_endpoint().GetMasterVolumeLevelScalar() * 100)


def set_volume(percent: int) -> int:
    value = max(0, min(100, int(percent)))
    endpoint = _volume_endpoint()
    endpoint.SetMasterVolumeLevelScalar(value / 100, None)
    actual = round(endpoint.GetMasterVolumeLevelScalar() * 100)
    if abs(actual - value) > 1:
        raise RuntimeError(f"Windows volume is {actual}%, not the requested {value}%.")
    return actual


def set_muted(muted: bool) -> bool:
    endpoint = _volume_endpoint()
    endpoint.SetMute(bool(muted), None)
    actual = bool(endpoint.GetMute())
    if actual != bool(muted):
        raise RuntimeError("Windows did not apply the requested mute setting.")
    return actual


def get_muted() -> bool:
    """Return Windows master mute state when exact volume support is installed."""
    return bool(_volume_endpoint().GetMute())


def _powershell(script: str) -> str:
    if os.name != "nt":
        raise RuntimeError("Display brightness control is only available on Windows.")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip() or "PowerShell command failed."
        raise RuntimeError(details)
    return result.stdout.strip()


def get_brightness() -> int:
    output = _powershell(
        "$b = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | "
        "Select-Object -First 1 -ExpandProperty CurrentBrightness; if ($null -eq $b) { throw 'No compatible display found' }; $b"
    )
    try:
        return max(0, min(100, int(output.splitlines()[-1])))
    except (ValueError, IndexError) as error:
        raise RuntimeError("Windows did not return a readable display brightness value.") from error


def set_brightness(percent: int) -> int:
    value = max(0, min(100, int(percent)))
    output = _powershell(
        "$value = " + str(value) + "; $monitors = Get-CimInstance -Namespace root/WMI "
        "-ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
        "if (-not $monitors) { throw 'No compatible display brightness control found' }; "
        "$monitors | ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName WmiSetBrightness "
        "-Arguments @{ Timeout = 1; Brightness = $value } | Out-Null }; 'OK'"
    )
    if "OK" not in output.splitlines():
        raise RuntimeError("Windows did not confirm the brightness change.")
    try:
        return get_brightness()
    except RuntimeError:
        # Some supported monitors apply brightness but do not report it afterwards.
        return value


_SETTINGS_URIS = {
    "main": "ms-settings:",
    "wifi": "ms-settings:network-wifi",
    "network": "ms-settings:network",
    "bluetooth": "ms-settings:bluetooth",
    "sound": "ms-settings:sound",
    "display": "ms-settings:display",
    "accessibility": "ms-settings:easeofaccess",
}


def open_settings_page(page: str) -> str:
    if os.name != "nt":
        raise RuntimeError("Windows Settings is only available on Windows.")
    key = str(page or "").strip().casefold()
    uri = _SETTINGS_URIS.get(key)
    if not uri:
        raise ValueError("That Windows Settings page is not allowlisted.")
    os.startfile(uri)
    return uri


def get_system_info() -> dict[str, str | int]:
    """Read basic OS and memory information without running user-provided commands."""
    info: dict[str, str | int] = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor() or "Unknown",
    }
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        memory = MEMORYSTATUSEX()
        memory.dwLength = ctypes.sizeof(memory)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            raise RuntimeError("Windows could not report system memory information.")
        info["memory_total_gb"] = round(memory.ullTotalPhys / (1024 ** 3))
        info["memory_available_gb"] = round(memory.ullAvailPhys / (1024 ** 3))
    return info
