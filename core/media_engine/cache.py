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
        candidates = [root] if root else [
            default_cache_root(),
            os.path.join(tempfile.gettempdir(),
                         "AnimeAIStudioData", "media_cache"),
            os.path.abspath("runtime_data/media_cache"),
        ]
        last_error: Optional[Exception] = None
        for candidate in candidates:
            if not candidate:
                continue
            try:
                self.root = os.path.abspath(candidate)
                for name in ("probe", "thumbnails", "waveforms"):
                    os.makedirs(os.path.join(self.root, name), exist_ok=True)
                last_error = None
                break
            except OSError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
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

    def waveform(self, path: str, buckets: int = 400,
                 start: float = 0.0, duration: Optional[float] = None
                 ) -> list[float]:
        """Return cached normalized waveform peaks for a time window."""
        buckets = max(8, min(4000, int(buckets)))
        key = self._key(path, "wave", buckets,
                        round(float(start), 3),
                        round(float(duration or 0.0), 3))
        with self._lock:
            cached = self._read("waveforms", key, ".json")
            if cached:
                try:
                    with open(cached, "r", encoding="utf-8") as handle:
                        return json.load(handle)
                except (OSError, ValueError):
                    pass
        import array
        args = [tool_path("ffmpeg"), "-hide_banner", "-loglevel", "error",
                "-ss", f"{max(0.0, float(start)):.3f}", "-i", path]
        if duration:
            args += ["-t", f"{max(0.1, float(duration)):.3f}"]
        args += ["-vn", "-ac", "1", "-ar", "8000",
                 "-f", "s16le", "-"]
        creationflags = (subprocess.CREATE_NO_WINDOW
                         if os.name == "nt" else 0)
        result = subprocess.run(args, capture_output=True, timeout=120,
                                creationflags=creationflags)
        if result.returncode != 0 or not result.stdout:
            return []
        samples = array.array("h")
        samples.frombytes(result.stdout[:len(result.stdout) // 2 * 2])
        if not samples:
            return []
        step = max(1, len(samples) // buckets)
        peaks = []
        for index in range(0, len(samples), step):
            chunk = samples[index:index + step]
            peaks.append(max(abs(value) for value in chunk) / 32768.0)
        peaks = peaks[:buckets]
        with self._lock:
            self._write("waveforms", key, ".json",
                        json.dumps(peaks).encode("utf-8"))
        return peaks

    def size_bytes(self) -> int:
        total = 0
        for name in ("probe", "thumbnails", "waveforms"):
            folder = os.path.join(self.root, name)
            if not os.path.isdir(folder):
                continue
            for item in Path(folder).glob("*"):
                if item.is_file():
                    try:
                        total += item.stat().st_size
                    except OSError:
                        pass
        return total

    def enforce_limit(self, max_bytes: int = 2 * 1024 ** 3) -> int:
        """Evict oldest cache files until the cache is under *max_bytes*.

        Returns the number of files removed.
        """
        if max_bytes <= 0:
            return 0
        entries = []
        for name in ("probe", "thumbnails", "waveforms"):
            folder = os.path.join(self.root, name)
            if not os.path.isdir(folder):
                continue
            for item in Path(folder).glob("*"):
                if item.is_file():
                    try:
                        entries.append((item.stat().st_mtime, item))
                    except OSError:
                        pass
        total = sum(item.stat().st_size for _, item in entries
                    if item.exists())
        removed = 0
        for _, item in sorted(entries):
            if total <= max_bytes:
                break
            try:
                size = item.stat().st_size
                item.unlink()
                total -= size
                removed += 1
            except OSError:
                pass
        return removed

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
