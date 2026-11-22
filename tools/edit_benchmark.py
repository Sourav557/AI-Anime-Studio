"""Measure the editor before and after Auto Edit."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.autopilot import auto_edit, quality_score
from core.editor.model import Timeline
from core.editor.project_sync import ensure_timeline
from core.project import load_project


def _metrics(timeline: Timeline) -> dict:
    videos = sorted(
        (clip for clip in timeline.clips if clip.role == "video" and clip.track == 0),
        key=lambda clip: clip.start)
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    gaps = [
        max(0.0, videos[i + 1].start - videos[i].end)
        for i in range(len(videos) - 1)]
    durations = [clip.duration for clip in videos]
    caption_seconds = sum(clip.duration for clip in captions)
    return {
        "video_clips": len(videos),
        "duration": round(timeline.duration, 3),
        "gap_seconds": round(sum(gaps), 3),
        "gap_ratio": round(
            sum(gaps) / max(0.1, timeline.duration), 3),
        "average_shot": round(statistics.mean(durations), 3) if durations else 0.0,
        "shot_stdev": round(statistics.pstdev(durations), 3)
        if len(durations) > 1 else 0.0,
        "hook_seconds": round(durations[0], 3) if durations else 0.0,
        "captions": len(captions),
        "caption_coverage": round(
            caption_seconds / max(0.1, timeline.duration), 3),
        "transitions": sum(
            1 for clip in videos if clip.transition is not None),
        "quality_score": quality_score(timeline),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("--out", default="acceptance/edit_benchmark.json")
    args = parser.parse_args()
    project = load_project(args.project)
    ensure_timeline(project)
    raw = Timeline.from_project(project)
    edited = auto_edit(Timeline.from_project(project), project)
    report = {
        "project": args.project,
        "raw": _metrics(raw),
        "auto": _metrics(edited),
        "human_rating": {
            "reviewer": "",
            "story": None,
            "pacing": None,
            "visual": None,
            "audio": None,
            "overall_0_10": None,
            "notes": "",
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))
    print(f"\nWritten to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
