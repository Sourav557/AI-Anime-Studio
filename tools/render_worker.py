"""Subprocess renderer used by the forced-kill resume soak."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.editor.model import Timeline, TimelineClip
from core.editor.render import render_timeline


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--clips", type=int, default=30)
    parser.add_argument("--duration", type=float, default=6.0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    args = parser.parse_args()

    timeline = Timeline(name="Resume soak")
    for index in range(args.clips):
        timeline.add(TimelineClip(
            args.source, start=index * args.duration,
            duration=args.duration, track=0,
            media_type="video", role="video"))
    render_timeline(
        timeline, args.output,
        {"width": args.width, "height": args.height, "fps": 30,
         "quality_preset": "Draft", "encoder": "libx264",
         "normalize_loudness": False},
        work_dir=args.work)
    print(json.dumps({"output": args.output}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
