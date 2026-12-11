"""Batch StoryCore test over a folder, with per-file checkpointing."""
from __future__ import annotations

import sys
import json
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import traceback
from core.storycore.pipeline import build_recap

FOLDER = Path(r"E:\manga\anime videos")
OUT = Path(r"E:\Anime AI Studio Data\batch_storycore")
STATE = OUT / "batch_state.json"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    videos = sorted(path for path in FOLDER.iterdir()
                    if path.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov"))
    state = {"videos": len(videos), "done": [], "failed": [],
             "started": time.time()}
    if STATE.is_file():
        state = json.loads(STATE.read_text(encoding="utf-8"))
    done = {row["source"] for row in state["done"]}
    for video in videos:
        if str(video) in done:
            continue
        started = time.time()
        try:
            result = build_recap(
                str(video), target_seconds=60,
                out_dir=str(OUT / video.stem),
                voice=False, use_bed=False)
            state["done"].append({
                "source": str(video), "seconds": round(time.time() - started, 1),
                "shots": len(result.memory.shots),
                "scenes": len(result.memory.scenes),
                "lines": len(result.plan.lines),
                "timeline": round(result.timeline.duration, 2),
                "report": result.report_path,
            })
        except Exception as exc:
            state["failed"].append({
                "source": str(video), "error": str(exc),
                "trace": traceback.format_exc()[-2000:]})
        STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps({"videos": len(videos), "done": len(state["done"]),
                      "failed": len(state["failed"])}, indent=2))


if __name__ == "__main__":
    main()
