"""Narration synthesis for StoryCore."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List, Sequence

from core.audio.tts_factory import build_tts_engine
from core.project import Project
from core.editor.model import TimelineClip
from core.storycore.schema import NarrationLine


def synthesize_lines(lines: Sequence[NarrationLine], project: Project,
                      out_dir: str) -> List[dict]:
    """Synthesize each narration line and return measured audio records."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    engine = build_tts_engine(project)
    voice = str(project.settings.get("voice", "en-US-AndrewNeural")
                or "en-US-AndrewNeural")
    rate = str(project.settings.get("tts_rate", "-4%") or "-4%")
    pitch = str(project.settings.get("tts_pitch", "+0Hz") or "+0Hz")
    style = str(project.settings.get("tts_style", "documentary")
                or "documentary")
    rows = []

    async def run():
        import asyncio
        sem = asyncio.Semaphore(4)
        async def one(index, line):
            async with sem:
                path = directory / f"{line.id}.mp3"
                duration = await engine.synthesize(
                    line.text, str(path), voice=voice, rate=rate,
                    pitch=pitch, style=style)
                line.target_seconds = max(0.5, float(duration))
                return index, {"line_id": line.id, "path": str(path),
                               "duration": line.target_seconds}
        results = await asyncio.gather(
            *(one(i, line) for i, line in enumerate(lines)))
        rows.extend(row for _, row in sorted(results))

    asyncio.run(run())
    return rows


def attach_narration(timeline, plan, records) -> int:
    """Attach measured narration audio under the visual choice timing."""
    by_line = {row["line_id"]: row for row in records}
    cursor = 0.0
    added = 0
    for line in plan.lines:
        row = by_line.get(line.id)
        if row:
            timeline.add(TimelineClip(
                row["path"], cursor, float(row["duration"]), track=2,
                media_type="audio", role="audio", name="Narration",
                audio_bus="dialogue"))
            added += 1
        cursor += max(float(line.target_seconds), 0.1)
    timeline._sort()
    return added
