import os
import subprocess
import psutil
from datetime import datetime
from pathlib import Path


def get_datetime():
    """Returns the current local date and time."""
    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M:%S")
    }


def get_cpu_usage():
    """Returns the current CPU usage."""
    return {
        "cpu_usage_percent": psutil.cpu_percent(interval=1),
        "logical_cores": psutil.cpu_count()
    }


def get_memory_usage():
    """Returns current RAM usage."""
    memory = psutil.virtual_memory()

    return {
        "total_gb": round(memory.total / 1024**3, 2),
        "used_gb": round(memory.used / 1024**3, 2),
        "available_gb": round(memory.available / 1024**3, 2),
        "usage_percent": memory.percent
    }


def get_battery_status():
    """Returns the battery level and charging status."""
    battery = psutil.sensors_battery()

    if battery is None:
        return {"error": "No battery detected."}

    return {
        "battery_percent": battery.percent,
        "charging": battery.power_plugged
    }


def open_application(name):
    """Opens an authorized Windows application."""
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