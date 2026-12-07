"""Real-video 1000-clip soak harness.

This does not generate fake media. It requires an actual folder containing at
least 1000 video files and records timeline-open time and RSS.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.editor.model import Timeline, TimelineClip

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


def discover(folder: str) -> list[str]:
    found = []
    for base, _dirs, files in os.walk(folder):
        for name in files:
            if os.path.splitext(name)[1].lower() in VIDEO_EXTENSIONS:
                found.append(os.path.join(base, name))
    return sorted(found)


def build_timeline(paths: list[str]) -> Timeline:
    timeline = Timeline(name="soak")
    cursor = 0.0
    for path in paths:
        clip = TimelineClip(
            source_path=path, start=cursor, duration=2.0,
            media_type="video", role="video", name=os.path.basename(path))
        timeline.add(clip)
        cursor += 2.0
    return timeline


def run(folder: str, minimum: int = 1000, soak_seconds: float = 0.0,
        interval: float = 10.0) -> dict:
    import psutil
    paths = discover(folder)
    if len(paths) < minimum:
        raise SystemExit(
            f"need at least {minimum} real video files, found {len(paths)} "
            f"in {folder}")
    process = psutil.Process()
    started = time.perf_counter()
    timeline = build_timeline(paths)
    open_seconds = time.perf_counter() - started
    peak = process.memory_info().rss
    samples = []
    deadline = time.time() + max(0.0, soak_seconds)
    while time.time() < deadline:
        time.sleep(min(interval, max(0.1, deadline - time.time())))
        rss = process.memory_info().rss
        peak = max(peak, rss)
        samples.append({"time": time.strftime("%H:%M:%S"),
                        "rss_mb": round(rss / 1024 / 1024, 1)})
    return {
        "folder": os.path.abspath(folder),
        "clips": len(paths),
        "open_seconds": round(open_seconds, 3),
        "rss_mb": round(process.memory_info().rss / 1024 / 1024, 1),
        "peak_rss_mb": round(peak / 1024 / 1024, 1),
        "soak_seconds": soak_seconds,
        "samples": samples,
        "timeline_duration": round(timeline.duration, 2),
        "decoded_all": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--min", type=int, default=1000)
    parser.add_argument("--soak", type=float, default=0.0)
    parser.add_argument("--interval", type=float, default=10.0)
    args = parser.parse_args()
    report = run(args.folder, args.min, args.soak, args.interval)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
