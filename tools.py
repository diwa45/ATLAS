import os
import platform
import subprocess
import psutil
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path


def is_container():
    """True when running in the ATLAS Compose environment."""
    return os.environ.get("ATLAS_CONTAINER") == "1"


def get_datetime():
    """Returns the current local date and time."""
    zone = os.environ.get("ATLAS_TZ") or (os.environ.get("TZ", "UTC") if is_container() else None)
    if zone:
        try:
            now = datetime.now(timezone.utc).astimezone(ZoneInfo(zone))
        except (ZoneInfoNotFoundError, ValueError):
            return {"error": "Invalid or unavailable time zone. Configure ATLAS_TZ."}
    else:
        now = datetime.now().astimezone()
    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "timezone": zone or now.tzname(),
        "utc_offset": now.strftime("%z"),
        "iso_datetime": now.isoformat(timespec="seconds"),
    }


def get_cpu_usage():
    """Returns the current CPU usage."""
    return {
        "cpu_usage_percent": psutil.cpu_percent(interval=1),
        "logical_cores": psutil.cpu_count(),
        **({"scope": "Container runtime; not host desktop metrics."} if is_container() else {})
    }


def get_memory_usage():
    """Returns current RAM usage."""
    memory = psutil.virtual_memory()

    return {
        "total_gb": round(memory.total / 1024**3, 2),
        "used_gb": round(memory.used / 1024**3, 2),
        "available_gb": round(memory.available / 1024**3, 2),
        "usage_percent": memory.percent,
        **({"scope": "Container runtime; not host desktop metrics."} if is_container() else {})
    }


def get_battery_status():
    """Returns the battery level and charging status."""
    if is_container():
        return {"error": "Host battery information is unavailable in Docker."}
    battery = psutil.sensors_battery()

    if battery is None:
        return {"error": "No battery detected."}

    return {
        "battery_percent": battery.percent,
        "charging": battery.power_plugged
    }


def open_application(name):
    """Opens an authorized Windows application."""
    if is_container() or platform.system() != "Windows":
        return {"error": "Opening host applications is available only in native Windows mode."}

    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"

    applications = {
        "notepad": system32 / "notepad.exe",
        "calculator": system32 / "calc.exe",
        "paint": system32 / "mspaint.exe"
    }

    if not isinstance(name, str):
        return {"error": "Invalid application name."}

    name = name.lower().strip()

    if name not in applications:
        return {
            "error": "Application not authorized.",
            "available": list(applications)
        }

    subprocess.Popen([str(applications[name])], shell=False)

    return {"status": "Launch requested", "application": name}