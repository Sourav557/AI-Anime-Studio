"""Generate fast candidate shot boundaries for local training data."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.ffmpeg_utils import probe


def scene_cuts(path: str, threshold: float = 0.3):
    command = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-filter:v", f"select='gt(scene,{threshold})',showinfo",
        "-an", "-f", "null", "-",
    ]
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg scene detection failed: {result.stderr[-500:]}")
    cuts = sorted({
        round(float(value), 3)
        for value in re.findall(r"pts_time:([0-9.]+)", result.stderr)
    })
    if not cuts or cuts[0] > 1.0:
        cuts.insert(0, 0.0)
    return cuts


def series_episode(name: str):
    match = re.search(r"(?i)(.*?)\s+(?:Episode|Ep\.?)\s*(\d+)", name)
    if match:
        return match.group(1).strip(), int(match.group(2))
    return Path(name).stem, 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--output", default="")
    parser.add_argument("--threshold", type=float, default=0.3)
    args = parser.parse_args()
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"Folder not found: {folder}", file=sys.stderr)
        return 1
    videos = sorted(folder.glob("*.mp4"))
    output = Path(args.output) if args.output else folder / "shot_candidates.json"
    result = {}
    for index, video in enumerate(videos, start=1):
        print(f"[{index}/{len(videos)}] {video.name}", flush=True)
        try:
            meta = probe(str(video))
            duration = round(float(meta.get("duration", 0)), 3)
            cuts = scene_cuts(str(video), args.threshold)
            shots = [
                {"start": start, "end": cuts[i + 1] if i + 1 < len(cuts) else duration}
                for i, start in enumerate(cuts)
            ]
            series, episode = series_episode(video.name)
            result[video.name] = {
                "path": str(video),
                "series": series,
                "episode": episode,
                "duration": duration,
                "width": meta.get("width"),
                "height": meta.get("height"),
                "audio": bool(meta.get("has_audio")),
                "cuts": cuts,
                "shots": shots,
                "label_source": f"ffmpeg scene>{args.threshold} (candidate; needs review)",
            }
        except Exception as exc:
            print(f"  ERROR: {exc}", flush=True)
            result[video.name] = {"path": str(video), "error": str(exc)}
        temp = output.with_suffix(".tmp")
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, ensure_ascii=False)
        os.replace(temp, output)
    print(f"Wrote {output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
