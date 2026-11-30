"""Low-resolution proxy media for the Assemble preview."""
from __future__ import annotations

import hashlib
import os

from core.ffmpeg_utils import run_ffmpeg


def proxy_directory(project_path: str) -> str:
    base = (os.path.dirname(os.path.abspath(project_path))
            if project_path else os.getcwd())
    return os.path.join(base, ".anime_ai_studio", "proxies")


def proxy_path(project_path: str, source_path: str,
               width: int = 540) -> str:
    stat = os.stat(source_path)
    digest = hashlib.sha1(
        f"{os.path.abspath(source_path)}|{stat.st_size}|{stat.st_mtime}|{width}"
        .encode("utf-8")).hexdigest()[:16]
    return os.path.join(proxy_directory(project_path), digest + ".mp4")


def proxy_status(project_path: str, source_path: str,
                 width: int = 540) -> dict:
    """Return the proxy state without launching FFmpeg."""
    if not project_path or not source_path or not os.path.isfile(source_path):
        return {"state": "missing", "path": "", "size": 0}
    destination = proxy_path(project_path, source_path, width)
    marker = destination + ".building"
    if os.path.exists(marker):
        return {"state": "building", "path": destination, "size": 0}
    if os.path.exists(destination):
        size = os.path.getsize(destination)
        if size > 1024:
            return {"state": "ready", "path": destination, "size": size}
        return {"state": "stale", "path": destination, "size": size}
    return {"state": "missing", "path": destination, "size": 0}


def proxy_manifest(project_path: str, sources: list[str],
                   width: int = 540) -> dict:
    """Summarize proxy status for a set of sources."""
    entries = [proxy_status(project_path, source, width)
               for source in sources]
    counts = {name: sum(1 for item in entries if item["state"] == name)
              for name in ("missing", "building", "ready", "stale")}
    counts["total"] = len(entries)
    counts["entries"] = entries
    return counts


def build_proxy(project_path: str, source_path: str,
                width: int = 540) -> str:
    destination = proxy_path(project_path, source_path, width)
    if os.path.exists(destination) and os.path.getsize(destination) > 1024:
        return destination
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    marker = destination + ".building"
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write("building")
    try:
        run_ffmpeg([
            "-i", source_path,
            "-vf", f"scale={width}:-2",
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "30",
            "-pix_fmt", "yuv420p",
            "-y", destination,
        ])
    finally:
        try:
            os.remove(marker)
        except OSError:
            pass
    return destination
