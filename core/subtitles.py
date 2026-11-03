"""SRT import/export for Script Studio."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from core.project import Project


def format_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds or 0) * 1000)))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def project_to_srt(project: Project, require_narration: bool = True) -> str:
    blocks = []
    for index, segment in enumerate(project.segments, start=1):
        text = (segment.narration or "").strip()
        if require_narration and not text:
            continue
        start = segment.visual.start or 0.0
        end = segment.visual.end or start + 2.0
        if end <= start:
            end = start + 2.0
        blocks.append(
            f"{len(blocks) + 1}\n{format_timestamp(start)} --> {format_timestamp(end)}\n{text}\n")
    return "\n".join(blocks)


def write_srt(project: Project, path: str, require_narration: bool = True) -> int:
    text = project_to_srt(project, require_narration=require_narration)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")
    return text.count("-->")
