"""Offline multilingual dubbing tracks.

Original narration is never overwritten. Each language is stored under
project.settings["dubs"][language] with translated text and audio paths.
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from typing import Awaitable, Callable, Optional

from core.project import Project


Translate = Callable[[str, str], Awaitable[str]]
Synthesize = Callable[[str, str, str], Awaitable[float]]


async def create_dub(
    project: Project,
    language: str,
    translate: Translate,
    synthesize: Synthesize,
    output_dir: str,
    voice: str = "",
) -> dict:
    language = language.strip()
    if not language:
        raise ValueError("target language is required")
    os.makedirs(output_dir, exist_ok=True)
    segments = []
    overflow = []
    for segment in project.segments:
        text = (segment.narration or "").strip()
        if not text:
            continue
        translated = (await translate(text, language)).strip()
        if not translated:
            raise ValueError(
                f"empty translation for segment {segment.id}")
        audio = os.path.join(
            output_dir, f"segment_{segment.id:04d}_{language}.wav")
        duration = float(await synthesize(translated, audio, voice))
        slot = max(0.0, float(segment.visual.end) - float(segment.visual.start))
        if slot and duration > slot:
            overflow.append(segment.id)
        segments.append({
            "segment_id": segment.id,
            "text": translated,
            "original": text,
            "audio": audio,
            "duration": duration,
            "slot": slot,
            "overflow": bool(slot and duration > slot),
        })
    track = {
        "language": language,
        "voice": voice or project.settings.get("voice", ""),
        "segments": segments,
        "overflow_segments": overflow,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "realtime": False,
    }
    project.settings.setdefault("dubs", {})[language] = track
    return track


def create_dub_sync(
    project: Project,
    language: str,
    translate: Translate,
    synthesize: Synthesize,
    output_dir: str,
    voice: str = "",
) -> dict:
    return asyncio.run(create_dub(
        project, language, translate, synthesize, output_dir, voice))


def dub_summary(project: Project) -> list[dict]:
    return [
        {
            "language": language,
            "segments": len(track.get("segments", [])),
            "overflow": len(track.get("overflow_segments", [])),
        }
        for language, track in project.settings.get("dubs", {}).items()
        if isinstance(track, dict)
    ]
