"""Scalable StoryCore episode ingestion.

The ingestor is intentionally model-agnostic: shot boundaries, frame metrics and
assets are cached immediately; transcript/VLM/character analysis can be added
later without re-decoding the episode.
"""
from __future__ import annotations
from core.paths import data_dir

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from core.ffmpeg_utils import probe
from core.perception.shots import get_shot_detector
from core.storycore.memory import StoryMemory, segment_scenes
from core.storycore.schema import ShotRecord

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(os.path.join(data_dir(), "storycore_cache"))


@dataclass
class IngestReport:
    source: str
    hash: str
    duration: float
    shots: int
    scenes: int
    cache_path: str
    errors: List[str]


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()[:24]


def _metrics_from_capture(capture, start: float,
                          end: float) -> Dict[str, float]:
    try:
        import cv2
    except ImportError:
        return {"motion": 0.0, "brightness": 0.0, "sharpness": 0.0,
                "quality": 0.5}
    capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, start) * 1000)
    ok, first = capture.read()
    if not ok:
        return {"motion": 0.0, "brightness": 0.0, "sharpness": 0.0,
                "quality": 0.5}
    capture.set(cv2.CAP_PROP_POS_MSEC,
                max(0.0, (start + end) / 2.0) * 1000)
    ok, second = capture.read()
    gray = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean()) / 255.0
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    motion = 0.0
    if ok:
        other = cv2.cvtColor(second, cv2.COLOR_BGR2GRAY)
        motion = float(abs(other.astype("float32")
                           - gray.astype("float32")).mean()) / 255.0
    sharpness = min(1.0, sharp / 500.0)
    return {"motion": motion, "brightness": brightness,
            "sharpness": sharpness, "quality": sharpness}


def ingest_episode(video_path: str, use_cache: bool = True) -> IngestReport:
    source = Path(video_path)
    if not source.is_file():
        raise FileNotFoundError(video_path)
    CACHE.mkdir(parents=True, exist_ok=True)
    digest = _hash_file(source)
    cache_path = CACHE / f"{digest}.storycore.json"
    if use_cache and cache_path.is_file():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return IngestReport(video_path, digest, data["duration"],
                            len(data["memory"]["shots"]),
                            len(data["memory"]["scenes"]),
                            str(cache_path), [])
    info = probe(str(source))
    detector = get_shot_detector({})
    boundaries = detector.detect(str(source))
    errors = []
    if not boundaries:
        duration = float(info.get("duration", 0.0) or 0.0)
        boundaries = [type("Boundary", (), {
            "start": 0.0, "end": max(1.0, duration)})()]
        errors.append("shot detector returned no boundaries")
    shots = []
    try:
        import cv2
        capture = cv2.VideoCapture(str(source))
    except ImportError:
        capture = None
    for index, boundary in enumerate(boundaries):
        start, end = float(boundary.start), float(boundary.end)
        metrics = (_metrics_from_capture(capture, start, end)
                   if capture is not None and capture.isOpened()
                   else {"motion": 0.0, "brightness": 0.0,
                         "quality": 0.5})
        shots.append(ShotRecord(
            f"shot_{index:05d}", str(source), start, end,
            brightness=metrics["brightness"],
            sharpness=metrics["sharpness"],
            motion=metrics["motion"], quality=metrics["quality"]))
    if capture is not None:
        capture.release()
    scenes = segment_scenes(shots)
    memory = StoryMemory(shots, scenes)
    payload = {
        "source": str(source),
        "hash": digest,
        "duration": float(info.get("duration", 0.0) or 0.0),
        "width": int(info.get("width", 0) or 0),
        "height": int(info.get("height", 0) or 0),
        "fps": float(info.get("fps", 0.0) or 0.0),
        "memory": memory.to_dict(),
        "errors": errors,
    }
    cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return IngestReport(str(source), digest, payload["duration"],
                        len(shots), len(scenes), str(cache_path), errors)


def ingest_folder(folder: str, workers: int = 2) -> List[IngestReport]:
    root = Path(folder)
    videos = [path for path in root.rglob("*")
              if path.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    reports = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(ingest_episode, str(path)): path
                   for path in videos}
        for future in as_completed(futures):
            try:
                reports.append(future.result())
            except Exception as exc:
                path = futures[future]
                reports.append(IngestReport(
                    str(path), "", 0, 0, 0, "", [str(exc)]))
    return sorted(reports, key=lambda item: item.source)


if __name__ == "__main__":
    import sys
    for report in ingest_folder(sys.argv[1] if len(sys.argv) > 1 else "."):
        print(report)
