"""Exercise the software Auto Edit path on real projects."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.autopilot import auto_edit, quality_score
from core.agent.qc import inspect_export
from core.agent.visual_direction import analyze_image
from core.editor.model import Timeline
from core.editor.render import render_timeline
from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import load_project

BASE = Path(r"E:\Anime AI Studio Data\auto_edit_test")
PROJECTS = [
    ("original", Path("acceptance/original_comic.json")),
    ("full_chapter", Path("acceptance/full_chapter_clean.json")),
    ("pilot", Path("acceptance/pilot_3min.json")),
]
LIMIT = 45.0
WIDTH, HEIGHT = 540, 960


def render(timeline, project, name):
    out = BASE / f"{name}.mp4"
    settings = dict(project.settings)
    settings.update({"width": WIDTH, "height": HEIGHT, "fps": 25,
                     "quality_preset": "Draft", "encoder": "libx264",
                     "video_bitrate": "", "audio_codec": "aac",
                     "audio_bitrate": "128k"})
    sliced = timeline.slice_range(0.0, min(LIMIT, timeline.duration))
    render_timeline(sliced, str(out), settings,
                    work_dir=str(BASE / f"work_{name}"))
    qc = inspect_export(str(out), expected_width=WIDTH,
                        expected_height=HEIGHT)
    frames = []
    duration = float(probe(str(out)).get("duration", LIMIT) or LIMIT)
    for index, at in enumerate((min(1.0, duration * .2),
                                duration * .5, max(.2, duration - 1.0))):
        frame = BASE / f"{name}_{index}.jpg"
        try:
            run_ffmpeg(["-ss", f"{at:.3f}", "-i", str(out),
                        "-frames:v", "1", "-q:v", "3", "-y", str(frame)])
        except Exception:
            continue
        signal = analyze_image(str(frame))
        if signal:
            frames.append(signal.as_dict())
    return qc.as_dict(), frames


def main() -> int:
    if BASE.exists():
        shutil.rmtree(BASE)
    BASE.mkdir(parents=True)
    rows = []
    for name, project_file in PROJECTS:
        project = load_project(str(project_file))
        timeline = Timeline.from_project(project)
        before = {
            "duration": timeline.duration,
            "clips": len(timeline.clips),
            "captions": sum(1 for c in timeline.clips if c.role == "caption"),
        }
        edited = auto_edit(timeline, project)
        after = {
            "duration": edited.duration,
            "clips": len(edited.clips),
            "captions": sum(1 for c in edited.clips if c.role == "caption"),
            "quality": quality_score(edited),
        }
        edited_twice = auto_edit(edited, project)
        twice = {
            "duration": edited_twice.duration,
            "clips": len(edited_twice.clips),
            "captions": sum(1 for c in edited_twice.clips
                            if c.role == "caption"),
        }
        qc, frames = render(edited, project, name)
        rows.append({
            "name": name, "before": before, "after": after,
            "second_pass": twice, "qc": qc, "frames": frames,
        })
    report = {"projects": rows, "limit": LIMIT}
    Path("acceptance/auto_edit_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rows:
        print(row["name"], row["before"], "->", row["after"],
              "twice", row["second_pass"], "qc", row["qc"]["ok"],
              "dur", row["qc"]["duration"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
