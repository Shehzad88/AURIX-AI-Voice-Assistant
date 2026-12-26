"""Read-only Windows/computer state helpers."""

from __future__ import annotations

import os
import socket
import shutil
from datetime import datetime


def _psutil():
    try:
        import psutil
    except ImportError as error:
        raise RuntimeError("Computer monitoring needs psutil. Install requirements-optional.txt.") from error
    return psutil


def resources() -> dict[str, object]:
    psutil = _psutil()
    virtual_memory = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.splitdrive(os.getcwd())[0] + os.sep)
    battery = psutil.sensors_battery()
    result: dict[str, object] = {
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "ram_percent": virtual_memory.percent,
        "ram_total_gb": round(virtual_memory.total / (1024 ** 3), 1),
        "ram_available_gb": round(virtual_memory.available / (1024 ** 3), 1),
        "disk_total_gb": round(disk.total / (1024 ** 3), 1),
        "disk_free_gb": round(disk.free / (1024 ** 3), 1),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M"),
    }
    if battery is not None:
        result.update({
            "battery_percent": round(battery.percent),
            "battery_charging": bool(battery.power_plugged),
        })
    return result


def running_applications(limit: int = 12) -> list[str]:
    psutil = _psutil()
    names: set[str] = set()
    for process in psutil.process_iter(["name"]):
        try:
            name = str(process.info.get("name") or "").strip()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if name:
            names.add(name)
    return sorted(names, key=str.casefold)[:limit]


def network_connected() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=1.5)
        return True
    except OSError:
        return False


def disk_usage(path: str = "") -> dict[str, float | str]:
    target = path or (os.path.splitdrive(os.getcwd())[0] + os.sep)
    usage = shutil.disk_usage(target)
    return {
        "path": target,
        "total_gb": round(usage.total / (1024 ** 3), 1),
        "free_gb": round(usage.free / (1024 ** 3), 1),
    }
