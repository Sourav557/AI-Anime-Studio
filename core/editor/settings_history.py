"""Persisted history for non-secret project settings."""
from __future__ import annotations

import json
import os
import time

_LIMIT = 30
_SENSITIVE = ("key", "token", "secret", "password", "credential")


def history_path(project_path: str) -> str:
    return os.path.join(
        os.path.dirname(os.path.abspath(project_path)),
        ".anime_ai_studio", "settings_history.json")


def _safe(settings: dict) -> dict:
    result = {}
    for key, value in settings.items():
        if any(part in str(key).lower() for part in _SENSITIVE):
            continue
        try:
            json.dumps(value)
        except (TypeError, ValueError):
            continue
        result[key] = value
    return result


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
        "before": _safe(before),
        "after": _safe(after),
    })
    _write(project_path, entries)


def entries(project_path: str) -> list:
    return _read(project_path)


def restore_at(project_path: str, index: int):
    items = _read(project_path)
    if index < 0 or index >= len(items):
        return None
    entry = items[index]
    _write(project_path, items[:index])
    return entry
