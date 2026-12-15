"""StoryCore command-line entry point."""
from __future__ import annotations
import os
from core.paths import data_dir

import argparse
import json

from core.storycore.pipeline import build_recap


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="storycore")
    sub = parser.add_subparsers(dest="command", required=True)
    recap = sub.add_parser("recap", help="Build a narrated recap")
    recap.add_argument("video")
    recap.add_argument("--seconds", type=float, default=60.0)
    recap.add_argument("--output", default=os.path.join(data_dir(), "storycore_cli"))
    recap.add_argument("--no-voice", action="store_true")
    recap.add_argument("--bed", action="store_true")
    recap.add_argument("--perceive", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "recap":
        result = build_recap(
            args.video, target_seconds=args.seconds, out_dir=args.output,
            voice=not args.no_voice, use_bed=args.bed,
            perceive=args.perceive)
        print(json.dumps({
            "shots": len(result.memory.shots),
            "scenes": len(result.memory.scenes),
            "lines": len(result.plan.lines),
            "duration": round(result.timeline.duration, 2),
            "report": result.report_path,
            "errors": result.errors,
        }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
