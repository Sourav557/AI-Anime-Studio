"""Create an anonymized raw-vs-Auto-Edit blind review package.

This tool does not invent human ratings. It produces the two videos, hides the
mapping, measures objective properties, and creates a rating form. The release
gate remains PENDING until real reviewers fill it in.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.autopilot import auto_edit, quality_score
from core.editor.model import Timeline
from core.editor.project_sync import ensure_timeline
from core.editor.render import render_timeline
from core.ffmpeg_utils import probe
from core.project import load_project


def _hash(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _metrics(timeline: Timeline, path: str) -> dict:
    videos = [c for c in timeline.clips
              if c.role == "video" and c.track == 0]
    captions = [c for c in timeline.clips if c.role == "caption"]
    gaps = sum(
        max(0.0, videos[i + 1].start - videos[i].end)
        for i in range(len(videos) - 1))
    info = probe(path)
    return {
        "duration": round(float(info.get("duration", 0.0)), 3),
        "width": info.get("width"),
        "height": info.get("height"),
        "video_clips": len(videos),
        "captions": len(captions),
        "gap_seconds": round(gaps, 3),
        "quality_score": quality_score(timeline),
        "sha256": _hash(path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("--out", default="acceptance/blind_benchmark")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()

    project = load_project(args.project)
    ensure_timeline(project)
    raw = Timeline.from_project(project)
    edited = auto_edit(Timeline.from_project(project), project)

    output = os.path.abspath(args.out)
    if os.path.isdir(output):
        shutil.rmtree(output)
    os.makedirs(output, exist_ok=True)

    rng = random.Random(args.seed)
    labels = ["A", "B"]
    rng.shuffle(labels)
    mapping = {labels[0]: "raw", labels[1]: "auto_edit"}
    paths = {
        "raw": os.path.join(output, "source_raw.mp4"),
        "auto_edit": os.path.join(output, "auto_edit.mp4"),
    }
    render_timeline(raw, paths["raw"], project.settings)
    render_timeline(edited, paths["auto_edit"], project.settings)

    for label in ("A", "B"):
        source = paths[mapping[label]]
        target = os.path.join(output, f"{label}.mp4")
        shutil.copyfile(source, target)

    metrics = {
        label: _metrics(raw if mapping[label] == "raw" else edited,
                        os.path.join(output, f"{label}.mp4"))
        for label in ("A", "B")
    }

    with open(os.path.join(output, "mapping.key.json"), "w",
              encoding="utf-8") as handle:
        json.dump({"seed": args.seed, "mapping": mapping,
                   "note": "Do not give this file to reviewers."},
                  handle, indent=2)

    with open(os.path.join(output, "rating_form.csv"), "w", newline="",
              encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "reviewer", "version_A_story", "version_A_pacing",
            "version_A_visual", "version_A_audio", "version_A_overall",
            "version_B_story", "version_B_pacing", "version_B_visual",
            "version_B_audio", "version_B_overall",
            "preferred_version", "would_watch_full_episode", "notes"])
        for index in range(1, 4):
            writer.writerow([f"reviewer_{index}"] + [""] * 13)

    report = {
        "project": args.project,
        "status": "PENDING_HUMAN_REVIEW",
        "target_overall": 8.0,
        "versions": metrics,
        "mapping_hidden_in": "mapping.key.json",
        "rating_form": "rating_form.csv",
        "instructions": (
            "Watch A.mp4 and B.mp4 in a randomized order. Do not open "
            "mapping.key.json. Rate story, pacing, visual and audio 0-10, "
            "then choose the preferred version."),
    }
    with open(os.path.join(output, "report.json"), "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)

    readme = f"""# Blind Edit Review

Project: `{args.project}`

Open `A.mp4` and `B.mp4`. Watch both fully before rating. Do not open
`mapping.key.json` until all reviewers have submitted.

Fill `rating_form.csv` with 0-10 scores for story, pacing, visual, audio and
overall. The release gate is met only when three reviewers average at least
{report['target_overall']:.1f}/10 for the Auto Edit version and prefer it in at
least two of three comparisons.

Objective metrics are in `report.json`; they do not replace human judgement.
"""
    with open(os.path.join(output, "README.md"), "w",
              encoding="utf-8") as handle:
        handle.write(readme)

    print(json.dumps(report, indent=2))
    print(f"\nPackage: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
