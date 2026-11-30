"""Disk-backed media caches: probes, thumbnails and waveform peaks.

The editor must never run ffprobe or extract the same thumbnail twice. Keys include
the source path, modification time and request parameters so stale entries cannot
be reused after a file changes.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional

from core.ffmpeg_utils import probe, tool_path


def default_cache_root() -> str:
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return os.path.join(base, "AnimeAIStudioData", "media_cache")


class MediaCache:
    """Thread-safe, content-addressed cache for media metadata and images."""

    def __init__(self, root: Optional[str] = None):
        self.root = os.path.abspath(root or default_cache_root())
        for name in ("probe", "thumbnails", "waveforms"):
            os.makedirs(os.path.join(self.root, name), exist_ok=True)
        self._lock = threading.RLock()

    def _key(self, path: str, *parts: Any) -> str:
        source = os.path.abspath(path)
        try:
            mtime = os.path.getmtime(source)
        except OSError:
            mtime = 0.0
        raw = "|".join([source, f"{mtime:.6f}"] + [str(p) for p in parts])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _read(self, kind: str, key: str, suffix: str) -> Optional[str]:
        path = os.path.join(self.root, kind, key + suffix)
        return path if os.path.exists(path) else None

    def _write(self, kind: str, key: str, suffix: str, data: bytes) -> str:
        target = os.path.join(self.root, kind, key + suffix)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=os.path.dirname(target),
                                    suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(temp, target)
        finally:
            if os.path.exists(temp):
                try:
                    os.remove(temp)
                except OSError:
                    pass
        return target

    def probe(self, path: str) -> dict:
        """Return cached ffprobe metadata for *path*."""
        key = self._key(path, "probe")
        with self._lock:
            cached = self._read("probe", key, ".json")
            if cached:
                try:
                    with open(cached, "r", encoding="utf-8") as handle:
                        return json.load(handle)
                except (OSError, ValueError):
                    pass
        info = probe(path)
        payload = json.dumps(info, sort_keys=True).encode("utf-8")
        with self._lock:
            self._write("probe", key, ".json", payload)
        return info

    def thumbnail(self, path: str, seconds: float = 0.0,
                  width: int = 180) -> Optional[str]:
        """Extract one JPEG thumbnail and return its cached path."""
        key = self._key(path, "thumb", round(float(seconds), 3), int(width))
        with self._lock:
            cached = self._read("thumbnails", key, ".jpg")
            if cached:
                return cached
        target = os.path.join(self.root, "thumbnails", key + ".jpg")
        temp = target + ".tmp.jpg"
        args = [
            tool_path("ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(0.0, float(seconds)):.3f}", "-i", path,
            "-frames:v", "1", "-vf", f"scale={int(width)}:-2",
            "-q:v", "3", "-y", temp,
        ]
        creationflags = (subprocess.CREATE_NO_WINDOW
                         if os.name == "nt" else 0)
        result = subprocess.run(args, capture_output=True, text=True,
                                timeout=30, creationflags=creationflags)
        if result.returncode != 0 or not os.path.exists(temp):
            if os.path.exists(temp):
                os.remove(temp)
            return None
        with self._lock:
            os.replace(temp, target)
        return target

    def clear(self) -> None:
        """Delete every cached entry owned by this service."""
        with self._lock:
            for name in ("probe", "thumbnails", "waveforms"):
                folder = os.path.join(self.root, name)
                if not os.path.isdir(folder):
                    continue
                for item in Path(folder).glob("*"):
                    if item.is_file():
                        try:
                            item.unlink()
                        except OSError:
                            pass
