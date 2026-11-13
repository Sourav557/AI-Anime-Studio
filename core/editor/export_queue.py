"""Persistent batch export queue for the Assemble editor."""
from __future__ import annotations

import json
import os
import tempfile


def _dir(project_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(project_path)),
                        ".anime_ai_studio")


def queue_path(project_path: str) -> str:
    return os.path.join(_dir(project_path), "export_queue.json")


def save_queue(project_path: str, jobs: list) -> str:
    path = queue_path(project_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {"jobs": [
        {"output": output, "settings": dict(settings)}
        for output, settings in jobs
    ]}
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return path


def load_queue(project_path: str) -> list:
    path = queue_path(project_path)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        jobs = []
        for item in data.get("jobs", []):
            output = item.get("output")
            settings = item.get("settings")
            if isinstance(output, str) and isinstance(settings, dict):
                jobs.append((output, settings))
        return jobs
    except (OSError, ValueError):
        return []


def clear_queue(project_path: str) -> None:
    try:
        os.remove(queue_path(project_path))
    except OSError:
        pass
