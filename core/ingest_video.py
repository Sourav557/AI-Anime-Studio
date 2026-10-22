"""Video ingestion module using PySceneDetect and ffmpeg probe."""
import logging
import os
from typing import Any, Callable, Dict, List, Optional

from scenedetect import detect, ContentDetector

from core.ffmpeg_utils import probe, FFmpegError
from core.project import Project, Segment, Visual
from core.cache import get_cache_key, get_cached_result, set_cached_result

logger = logging.getLogger(__name__)

def ingest_video(
    video_path: str,
    threshold: float = 27.0,
    min_scene_len: float = 1.5,
    on_progress: Optional[Callable[[float], None]] = None
) -> List[Dict[str, Any]]:
    """Detect scenes in video, merge short scenes (< 1.5s), and return segment dicts."""
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")

    info = probe(video_path)
    duration = info["duration"]

    logger.info(f"Running PySceneDetect on {video_path} with threshold {threshold}")
    try:
        scene_list = detect(video_path, ContentDetector(threshold=threshold))
    except Exception as e:
        raise RuntimeError(f"PySceneDetect failed on {video_path}: {e}")

    if on_progress:
        on_progress(50.0)

    raw_segments = []
    for scene in scene_list:
        start_sec = scene[0].get_seconds()
        end_sec = scene[1].get_seconds()
        raw_segments.append({"start": start_sec, "end": end_sec})

    if not raw_segments:
        raw_segments = [{"start": 0.0, "end": duration}]

    merged_segments: List[Dict[str, float]] = []
    for seg in raw_segments:
        length = seg["end"] - seg["start"]
        if length < min_scene_len and merged_segments:
            merged_segments[-1]["end"] = seg["end"]
        elif length < min_scene_len and not merged_segments:
            merged_segments.append(seg)
        else:
            merged_segments.append(seg)

    final_segments = []
    for seg in merged_segments:
        length = seg["end"] - seg["start"]
        if length < min_scene_len and final_segments:
            final_segments[-1]["end"] = seg["end"]
        else:
            final_segments.append(seg)

    if not final_segments:
        final_segments = [{"start": 0.0, "end": duration}]

    if final_segments and duration > 0:
        if final_segments[-1]["end"] < duration:
            final_segments[-1]["end"] = duration

    result_segments = []
    for idx, seg in enumerate(final_segments, start=1):
        result_segments.append({
            "id": idx,
            "visual": {
                "type": "clip",
                "file": video_path,
                "start": round(seg["start"], 3),
                "end": round(seg["end"], 3),
                "crop": None
            },
            "dialogue": [],
            "analysis": "",
            "narration": "",
            "word_budget": int(max(5, (seg["end"] - seg["start"]) * 2.5)),
            "audio": {"file": None, "duration": None},
            "characters": [],
            "hook_score": None,
            "user_edited": False
        })

    if on_progress:
        on_progress(100.0)

    return result_segments
