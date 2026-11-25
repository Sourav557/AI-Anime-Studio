"""Higher-level editing operations: match cuts, montage and cutaways."""
from __future__ import annotations

import os
from typing import Iterable, List

import numpy as np

from core.agent.tools import AgentToolError
from core.editor.model import Timeline, TimelineClip


def visual_similarity(first: str, second: str) -> float:
    """Histogram similarity between two still images, 0..1."""
    from PIL import Image
    try:
        a = Image.open(first).convert("RGB").resize((128, 128))
        b = Image.open(second).convert("RGB").resize((128, 128))
    except Exception:
        return 0.0
    ha = np.histogram(np.asarray(a), bins=16, range=(0, 256))[0].astype(float)
    hb = np.histogram(np.asarray(b), bins=16, range=(0, 256))[0].astype(float)
    ha /= max(1.0, ha.sum())
    hb /= max(1.0, hb.sum())
    return float(np.minimum(ha, hb).sum())


def match_cut(timeline: Timeline, first_id: int, second_id: int,
              minimum_similarity: float = 0.35) -> str:
    first = timeline.find(int(first_id))
    second = timeline.find(int(second_id))
    if first is None or second is None:
        raise AgentToolError("match_cut needs two existing clips.")
    score = visual_similarity(first.source_path, second.source_path)
    if score < minimum_similarity:
        raise AgentToolError(
            f"Shots are not visually similar enough ({score:.2f}).")
    second.start = first.end
    second.transition = 0.0
    second.effects["match_cut"] = True
    timeline._sort()
    return f"matched clip {second.id} to {first.id} ({score:.2f})"


def build_montage(timeline: Timeline, clip_ids: Iterable[int],
                  shot_seconds: float = 1.2) -> str:
    ids = [int(value) for value in clip_ids]
    if len(ids) < 2:
        raise AgentToolError("build_montage needs at least two clips.")
    clips = [timeline.find(clip_id) for clip_id in ids]
    if any(clip is None for clip in clips):
        raise AgentToolError("Montage clip does not exist.")
    start = min(clip.start for clip in clips)
    for clip in clips:
        clip.start = start
        clip.trim_end(start + max(0.3, shot_seconds))
        clip.transition = 0.0
        start = clip.end
    timeline._sort()
    return f"built a montage from {len(clips)} clips"


def select_cutaway(timeline: Timeline, folder: str, at: float,
                   duration: float = 1.2) -> str:
    if not folder or not os.path.isdir(folder):
        raise AgentToolError("Cutaway folder does not exist.")
    candidates: List[str] = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".mp4",
                                  ".mov", ".mkv")):
            candidates.append(os.path.join(folder, name))
    if not candidates:
        raise AgentToolError("No cutaway media found.")
    path = candidates[0]
    clip = TimelineClip(
        source_path=path, start=max(0.0, float(at)),
        duration=max(0.2, float(duration)), track=1, name="Cutaway",
        media_type="image" if path.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp")) else "video",
        role="video")
    timeline.add(clip)
    return f"selected cutaway {os.path.basename(path)}"
