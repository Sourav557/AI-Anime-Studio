"""Opt-in, local-only product diagnostics.

No network upload and no media/project content is collected.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()


def telemetry_dir() -> Path:
    roaming = os.environ.get("APPDATA")
    if roaming:
        return Path(roaming) / "Anime AI Studio" / "diagnostics"
    return Path.home() / ".anime_ai_studio"


def telemetry_path() -> Path:
    return telemetry_dir() / "telemetry.json"


def _read() -> dict:
    path = telemetry_path()
    if not path.exists():
        return {"enabled": False, "counters": {}, "events": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
        data.setdefault("enabled", False)
        data.setdefault("counters", {})
        data.setdefault("events", [])
        return data
    except (OSError, ValueError):
        return {"enabled": False, "counters": {}, "events": []}


def is_enabled() -> bool:
    return bool(_read().get("enabled", False))


def set_enabled(enabled: bool) -> None:
    with _LOCK:
        data = _read()
        data["enabled"] = bool(enabled)
        try:
            _write(data)
        except OSError:
            pass


def record(event: str, detail: str = "") -> None:
    """Record a bounded local counter/event only when opted in."""
    if not event:
        return
    with _LOCK:
        data = _read()
        if not data.get("enabled"):
            return
        counters = data.setdefault("counters", {})
        counters[event] = int(counters.get(event, 0)) + 1
        events = data.setdefault("events", [])
        events.append({
            "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "event": event,
            "detail": detail[:120],
        })
        data["events"] = events[-100:]
        try:
            _write(data)
        except OSError:
            pass


def snapshot() -> dict:
    return _read()


def _write(data: dict) -> None:
    directory = telemetry_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = telemetry_path()
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(temp, path)
