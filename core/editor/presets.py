"""JSON import/export for export presets."""
from __future__ import annotations

import json
import os
import tempfile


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
