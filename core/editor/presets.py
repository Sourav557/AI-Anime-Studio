"""JSON import/export for export presets."""
from __future__ import annotations

import json
import os
import time


def library_path() -> str:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(
            appdata, "Anime AI Studio", "export_presets.json")
    return os.path.join(
        os.path.expanduser("~"), ".anime_ai_studio", "export_presets.json")


def sync_path(folder: str) -> str:
    return os.path.join(folder, "anime_ai_studio_presets.json")


def load_library(path: str | None = None,
                 fallback: str | None = None,
                 extra: str | None = None) -> dict:
    targets = [path or library_path()]
    if fallback:
        targets.append(fallback)
    if extra:
        targets.append(extra)
    merged = {}
    for target in reversed(targets):
        if not os.path.exists(target):
            continue
        try:
            merged.update(load_presets(target))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return merged


def save_library(presets: dict, path: str | None = None,
                 fallback: str | None = None) -> bool:
    targets = [path or library_path()]
    if fallback:
        targets.append(fallback)
    for target in targets:
        try:
            save_presets(target, presets)
            return True
        except OSError:
            continue
    return False


def _unique_name(name: str, existing: dict) -> str:
    candidate = name
    index = 2
    while candidate in existing:
        candidate = f"{name} {index}"
        index += 1
    return candidate


def merge_presets(current: dict, incoming: dict):
    """Incoming presets win, but conflicting local presets are preserved."""
    merged = dict(current)
    conflicts = []
    for name, values in incoming.items():
        if name in merged and merged[name] != values:
            local_name = _unique_name(f"{name} (local)", merged)
            merged[local_name] = merged[name]
            conflicts.append((name, local_name))
        merged[name] = values
    return merged, conflicts


def resolve_conflicts(current: dict, incoming: dict,
                      modes: dict) -> dict:
    """Resolve same-name conflicts as local, remote, or both."""
    merged = dict(current)
    for name, values in incoming.items():
        mode = modes.get(name, "both")
        if name in merged and merged[name] != values:
            if mode == "local":
                continue
            if mode == "both":
                local_name = _unique_name(f"{name} (local)", merged)
                merged[local_name] = merged[name]
        merged[name] = values
    return merged


def _conflict_log_path(project_path: str) -> str:
    return os.path.join(
        os.path.dirname(os.path.abspath(project_path)),
        ".anime_ai_studio", "preset_conflicts.json")


def append_conflict(project_path: str, name: str, mode: str,
                    local_name: str = "") -> None:
    path = _conflict_log_path(project_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                items = json.load(handle)
            if not isinstance(items, list):
                items = []
        else:
            items = []
    except (OSError, ValueError):
        items = []
    items.append({
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "name": name,
        "mode": mode,
        "local_name": local_name,
    })
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(items[-100:], handle, indent=2)
    os.replace(temp, path)


def conflict_log(project_path: str) -> list:
    path = _conflict_log_path(project_path)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def prune_conflicts(presets: dict):
    """Remove automatically preserved local conflict copies."""
    clean = {name: value for name, value in presets.items()
             if " (local)" not in name}
    removed = sorted(set(presets) - set(clean))
    return clean, removed


def merge_into_library(presets: dict, deleted=None,
                       path: str | None = None,
                       fallback: str | None = None,
                       extra: str | None = None):
    """Merge local changes into the shared library without dropping others."""
    merged = load_library(path, fallback, extra)
    for name in deleted or ():
        merged.pop(name, None)
    merged.update(presets)
    saved = save_library(merged, path, fallback)
    if extra:
        saved = save_library(merged, path=extra) or saved
    return merged, saved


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
    temp = path + ".tmp"
    try:
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(presets, handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except OSError:
                pass
    return path
