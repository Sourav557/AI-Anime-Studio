"""Shared writable data directory; can be moved off the system drive."""
from __future__ import annotations

import os
import tempfile


def data_dir() -> str:
    override = os.environ.get("ANIME_DATA_DIR", "").strip()
    if override:
        path = override
    else:
        base = (os.environ.get("LOCALAPPDATA")
                or os.path.expanduser("~/.local/share"))
        path = os.path.join(base, "AnimeAIStudioData")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.join(tempfile.gettempdir(), "AnimeAIStudioData")
        os.makedirs(path, exist_ok=True)
    return path
