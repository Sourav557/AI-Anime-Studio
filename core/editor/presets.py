"""JSON import/export for export presets."""
from __future__ import annotations

import json
import os
import tempfile


def library_path() -> str:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(
            appdata, "Anime AI Studio", "export_presets.json")
    return os.path.join(
        os.path.expanduser("~"), ".anime_ai_studio", "export_presets.json")


def load_library(path: str | None = None) -> dict:
    target = path or library_path()
    if not os.path.exists(target):
        return {}
    try:
        return load_presets(target)
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def save_library(presets: dict, path: str | None = None) -> bool:
    target = path or library_path()
    try:
        save_presets(target, presets)
        return True
    except OSError:
        return False


def load_presets(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Preset file must contain a JSON object.")
    presets = {}
    for name, value in data.items():
        if isinstance(name, str) and isinstance(value, dict):
            presets[name] = value
    return presets


def save_presets(path: str, presets: dict) -> str:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory, suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(presets, handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return path
