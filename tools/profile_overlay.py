"""Profile base, audio and overlay render costs."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.editor.model import Timeline, TimelineClip
from core.editor.render import render_timeline


def make_timeline(source, seconds, overlay_count, overlay_image):
    timeline = Timeline(name="profile")
    count = max(1, int(seconds / 6))
    for index in range(count):
        timeline.add(TimelineClip(
            source, start=index * 6.0, duration=6.0, track=0,
            media_type="video", role="video"))
    if overlay_count:
        spacing = seconds / overlay_count
        for index in range(overlay_count):
            timeline.add(TimelineClip(
                overlay_image, start=index * spacing + 2.0,
                duration=4.0, track=1, media_type="image",
                role="video", opacity=0.7, scale=0.3))
    return timeline


def run_case(name, timeline, settings, directory):
    output = os.path.join(directory, f"{name}.mp4")
    started = time.perf_counter()
    render_timeline(
        timeline, output, settings,
        work_dir=os.path.join(directory, f"work_{name}"))
    return {
        "case": name,
        "seconds": round(time.perf_counter() - started, 3),
        "bytes": os.path.getsize(output),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=600)
    parser.add_argument("--source", default="samples/test.mp4")
    parser.add_argument(
        "--overlay", default="samples/audio/comic_title.png")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    directory = tempfile.mkdtemp(prefix="assemble_profile_")
    settings = {
        "width": 1920, "height": 1080, "fps": 30,
        "quality_preset": "Draft", "encoder": "libx264",
        "normalize_loudness": False,
    }
    results = []
    try:
        for count in (0, 1, 5, 10, 20, 40):
            timeline = make_timeline(
                args.source, args.seconds, count, args.overlay)
            results.append(run_case(
                f"overlays_{count}", timeline, settings, directory))
    finally:
        if not args.keep:
            shutil.rmtree(directory, ignore_errors=True)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
