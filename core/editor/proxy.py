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


def build_proxy(project_path: str, source_path: str,
                width: int = 540) -> str:
    destination = proxy_path(project_path, source_path, width)
    if os.path.exists(destination) and os.path.getsize(destination) > 1024:
        return destination
    os.makedirs(os.path.dirname(destination), exist_ok=True)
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
    return destination
