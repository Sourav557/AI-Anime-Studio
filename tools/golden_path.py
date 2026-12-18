"""Golden-path proof: synthetic episode -> recap -> editor -> export.

Run:  python tools/golden_path.py [out_dir]

Creates a synthetic 3-scene episode with ffmpeg, runs the StoryCore
recap pipeline (no voice synthesis, so it works fully offline),
saves it as an editor project (project JSON + timeline state),
reloads the timeline the way Assemble does, exports with
render_timeline, and prints a JSON report with the output file and
its probed duration. Exits non-zero if any stage fails.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def make_synthetic_episode(path: str) -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not available")
    scenes = [("0x243b6b", 440), ("0x6b243b", 554), ("0x246b3b", 659)]
    inputs, filters = [], []
    for index, (color, _freq) in enumerate(scenes):
        inputs += ["-f", "lavfi", "-i",
                   f"color=c={color}:size=320x240:rate=24:duration=4"]
        filters.append(
            f"[{index}:v]drawbox=x='20+40*t':y=90:w=60:h=60:"
            f"color=white@0.85:t=fill[v{index}]")
    inputs += ["-f", "lavfi", "-i", "sine=frequency=440:duration=12"]
    filters.append("[v0][v1][v2]concat=n=3:v=1:a=0[vout]")
    subprocess.run(
        [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vout]", "-map", "3:a", "-c:v", "libx264",
         "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", path],
        check=True, capture_output=True, text=True, timeout=120)
    return path


def run_golden_path(out_dir: str) -> dict:
    from core.editor.render import render_timeline
    from core.editor.storage import load_timeline, save_timeline
    from core.ffmpeg_utils import probe
    from core.project import Project, save_project
    from core.storycore.pipeline import build_recap

    os.makedirs(out_dir, exist_ok=True)
    episode = make_synthetic_episode(
        os.path.join(out_dir, "synthetic_episode.mp4"))
    result = build_recap(
        episode, target_seconds=9.0, out_dir=out_dir,
        use_cache=False, voice=False)
    timeline = result.timeline
    if not timeline.clips:
        raise RuntimeError("recap pipeline produced an empty timeline")

    project = Project(name="Golden Path Recap")
    project.source_files = [episode]
    project.settings.update({
        "width": 320, "height": 240, "fps": 24,
        "quality_preset": "Draft", "caption_mode": "burn_in"})
    project_path = os.path.join(out_dir, "golden_project.json")
    save_project(project, project_path)
    save_timeline(timeline, project_path)

    # Reload exactly what the editor would open, then export that.
    reloaded = load_timeline(project_path)
    if reloaded is None or not reloaded.clips:
        raise RuntimeError("editor timeline did not reload")
    output = os.path.join(out_dir, "golden_export.mp4")
    render_timeline(reloaded, output, project.settings)
    info = probe(output)
    report = {
        "episode": episode,
        "recap_report": result.report_path,
        "timeline_clips": len(reloaded.clips),
        "timeline_duration": round(reloaded.duration, 3),
        "project": project_path,
        "output": output,
        "output_bytes": os.path.getsize(output),
        "output_duration": round(float(info.get("duration") or 0), 3),
        "has_audio": bool(info.get("has_audio")),
        "errors": result.errors,
    }
    if report["output_duration"] <= 0 or report["output_bytes"] <= 0:
        raise RuntimeError(f"export looks empty: {report}")
    return report


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        "outputs", "golden_path")
    print(json.dumps(run_golden_path(target), indent=2))
