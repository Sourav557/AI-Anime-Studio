"""Full-length StoryCore mode: keep the complete episode, add our narration."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

from core.editor.model import Timeline, TimelineClip
from core.storycore.schema import NarrationLine


def build_full_timeline(video_path: str, duration: float,
                        narration: List[dict],
                        lines: List[NarrationLine]) -> Timeline:
    """Full video on track 0; our TTS clips spread across the runtime."""
    timeline = Timeline()
    timeline.add(TimelineClip(
        video_path, 0.0, duration, in_point=0.0, track=0,
        name=Path(video_path).stem, media_type="video", role="video"))
    rows = [row for row in narration if Path(row["path"]).is_file()]
    if not rows:
        raise RuntimeError("No narration audio files")
    step = duration / max(1, len(rows))
    for index, row in enumerate(rows):
        line = lines[index] if index < len(lines) else None
        start = min(duration - 0.1, index * step)
        audio_duration = min(float(row["duration"]), duration - start)
        timeline.add(TimelineClip(
            row["path"], start, audio_duration, track=2,
            media_type="audio", role="audio", name="Narration",
            audio_bus="dialogue"))
        if line is not None:
            timeline.add(TimelineClip(
                "", start, audio_duration, track=3,
                media_type="caption", role="caption",
                name="Narration", text=line.text))
    timeline._sort()
    return timeline


def load_narration(directory: str) -> List[dict]:
    rows = []
    for path in sorted(Path(directory).glob("*.mp3")):
        from core.ffmpeg_utils import probe
        rows.append({"path": str(path),
                     "duration": float(probe(str(path)).get("duration", 0.0))})
    return rows


if __name__ == "__main__":
    import sys
    from core.storycore.render import render_recap
    from core.editor.model import Timeline as T

    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    duration = float(report["duration"])
    narration = load_narration(sys.argv[2])
    lines = [NarrationLine.from_dict(row) for row in report["plan"]["lines"]]
    timeline = build_full_timeline(report["source"], duration,
                                   narration, lines)
    class Result:
        pass
    result = Result()
    result.timeline = timeline
    print(render_recap(result, sys.argv[3]))
