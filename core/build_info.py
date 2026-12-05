"""Exact build identity for installed-build verification."""
from __future__ import annotations

import hashlib
import os
import sys

APP_VERSION = "1.1.0"


def build_id() -> str:
    """Stable short identity for the running executable or source tree."""
    executable = os.path.abspath(sys.executable)
    try:
        stat = os.stat(executable)
        raw = f"{executable}|{stat.st_size}|{stat.st_mtime_ns}"
    except OSError:
        raw = executable
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def build_label() -> str:
    return f"Anime AI Studio v{APP_VERSION} · b{build_id()}"


def build_diagnostics() -> dict:
    return {
        "version": APP_VERSION,
        "build_id": build_id(),
        "executable": os.path.abspath(sys.executable),
        "frozen": bool(getattr(sys, "frozen", False)),
    }
