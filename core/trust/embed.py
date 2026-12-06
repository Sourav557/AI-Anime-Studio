"""Embed AI disclosure metadata into exported media containers."""
from __future__ import annotations

import os

from core.ffmpeg_utils import run_ffmpeg
from core.trust.disclosure import build_disclosure


def disclosure_metadata(project) -> dict:
    data = build_disclosure(project)
    models = ", ".join(sorted(data.get("models", {}))) or "none"
    return {
        "title": project.name or "Untitled project",
        "comment": data["disclosure"],
        "description": f"AI models: {models}. {data['disclosure']}",
        "encoded_by": data["tool"],
    }


def embed_disclosure(project, media_path: str) -> str:
    if not os.path.exists(media_path):
        raise FileNotFoundError(media_path)
    temp = media_path + ".meta.tmp.mp4"
    metadata = disclosure_metadata(project)
    args = ["-y", "-i", media_path, "-map", "0", "-c", "copy"]
    for key, value in metadata.items():
        args.extend(["-metadata", f"{key}={value}"])
    args.extend(["-movflags", "+faststart", temp])
    try:
        run_ffmpeg(args)
        os.replace(temp, media_path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return media_path
