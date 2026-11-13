"""Atomic, versioned autosave and crash-marker storage for Assemble."""
from __future__ import annotations

import json
import os
import tempfile
import time
from typing import List, Optional

from core.editor.model import Timeline

MAX_VERSIONS = 20


def _state_dir(project_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(project_path)),
                        ".anime_ai_studio")


def autosave_path(project_path: str) -> str:
    return os.path.join(_state_dir(project_path), "assemble_autosave.json")


def versions_dir(project_path: str) -> str:
    return os.path.join(_state_dir(project_path), "versions")


def crash_marker_path(project_path: str) -> str:
    return os.path.join(_state_dir(project_path), "session_active.json")


def _atomic_write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def save_timeline(timeline: Timeline, project_path: str,
                  create_version: bool = False) -> str:
    """Save the current autosave and optionally snapshot a version."""
    path = autosave_path(project_path)
    _atomic_write_json(path, timeline.to_dict())
    if create_version:
        create_snapshot(timeline, project_path)
    return path


def create_snapshot(timeline: Timeline, project_path: str) -> str:
    directory = versions_dir(project_path)
    os.makedirs(directory, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    unique = f"{stamp}_{int(time.time() * 1000) % 1000:03d}"
    path = os.path.join(directory, f"assemble_{unique}.json")
    _atomic_write_json(path, timeline.to_dict())
    _prune_versions(directory)
    return path


def _prune_versions(directory: str) -> None:
    files = sorted(
        (os.path.join(directory, name) for name in os.listdir(directory)
         if name.endswith(".json")),
        key=lambda path: os.path.getmtime(path))
    for old in files[:-MAX_VERSIONS]:
        try:
            os.remove(old)
        except OSError:
            pass


def load_timeline(project_path: str):
    path = autosave_path(project_path)
    if not os.path.exists(path):
        return None
    return load_timeline_file(path)


def load_timeline_file(path: str):
    with open(path, encoding="utf-8") as handle:
        return Timeline.from_dict(json.load(handle))


def recovery_candidates(project_path: str) -> List[dict]:
    """Return newest-first recovery candidates with path and timestamp."""
    candidates = []
    main = autosave_path(project_path)
    if os.path.exists(main):
        candidates.append({
            "path": main,
            "label": "Latest autosave",
            "mtime": os.path.getmtime(main),
        })
    directory = versions_dir(project_path)
    if os.path.isdir(directory):
        for name in os.listdir(directory):
            if not name.endswith(".json"):
                continue
            path = os.path.join(directory, name)
            candidates.append({
                "path": path,
                "label": name,
                "mtime": os.path.getmtime(path),
            })
    candidates.sort(key=lambda item: item["mtime"], reverse=True)
    return candidates


def clear_autosave(project_path: str) -> None:
    try:
        os.remove(autosave_path(project_path))
    except OSError:
        pass


def mark_session_started(project_path: str) -> None:
    _atomic_write_json(crash_marker_path(project_path), {
        "pid": os.getpid(),
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
    })


def mark_session_clean(project_path: str) -> None:
    try:
        os.remove(crash_marker_path(project_path))
    except OSError:
        pass


def crashed_session(project_path: str) -> Optional[dict]:
    path = crash_marker_path(project_path)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}
