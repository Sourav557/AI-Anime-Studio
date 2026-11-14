"""Persisted history for media-bin changes."""
from __future__ import annotations

import json
import os
import time

_LIMIT = 50
_KEYS = ("media_bins", "media_bins_order")


def history_path(project_path: str) -> str:
    return os.path.join(
        os.path.dirname(os.path.abspath(project_path)),
        ".anime_ai_studio", "bin_history.json")


def _read(project_path: str) -> list:
    path = history_path(project_path)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _write(project_path: str, entries: list) -> None:
    path = history_path(project_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(entries[-_LIMIT:], handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except OSError:
                pass


def append(project_path: str, action: str, before: dict,
           after: dict) -> None:
    entries = _read(project_path)
    entries.append({
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "action": action,
        "before": {key: before.get(key, {}) for key in _KEYS},
        "after": {key: after.get(key, {}) for key in _KEYS},
    })
    _write(project_path, entries)


def entries(project_path: str) -> list:
    return _read(project_path)


def latest(project_path: str):
    entries = _read(project_path)
    return entries[-1] if entries else None


def restore_at(project_path: str, index: int):
    entries = _read(project_path)
    if index < 0 or index >= len(entries):
        return None
    entry = entries[index]
    _write(project_path, entries[:index])
    return entry


def pop_latest(project_path: str):
    entries = _read(project_path)
    if not entries:
        return None
    entry = entries.pop()
    _write(project_path, entries)
    return entry


def clear(project_path: str) -> None:
    try:
        os.remove(history_path(project_path))
    except OSError:
        pass
