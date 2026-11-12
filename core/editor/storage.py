"""Atomic autosave storage for the native Assemble timeline."""
from __future__ import annotations

import json
import os
import tempfile

from core.editor.model import Timeline


def autosave_path(project_path: str) -> str:
    directory = os.path.join(os.path.dirname(os.path.abspath(project_path)),
                             ".anime_ai_studio")
    return os.path.join(directory, "assemble_autosave.json")


def save_timeline(timeline: Timeline, project_path: str) -> str:
    path = autosave_path(project_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(timeline.to_dict(), handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return path


def load_timeline(project_path: str):
    path = autosave_path(project_path)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return Timeline.from_dict(json.load(handle))


def clear_autosave(project_path: str) -> None:
    try:
        os.remove(autosave_path(project_path))
    except OSError:
        pass
