"""Named face identity matching boundary.

An embedding backend (InsightFace/ArcFace) supplies vectors; this module does
the matching, thresholding and series-bible naming.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from core.storycore.schema import CharacterRecord


@dataclass
class FaceSample:
    shot_id: str
    embedding: List[float]


def _cosine(left: List[float], right: List[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    nl = sum(a * a for a in left) ** 0.5
    nr = sum(b * b for b in right) ** 0.5
    return dot / (nl * nr) if nl and nr else 0.0


def assign_names(faces: Iterable[FaceSample],
                 cast: Iterable[CharacterRecord],
                 threshold: float = 0.62) -> Dict[str, str]:
    """Map shot IDs to the closest named cast character."""
    result = {}
    for face in faces:
        best_name, best_score = "", 0.0
        for character in cast:
            score = _cosine(face.embedding, character.appearance)
            if score > best_score:
                best_name, best_score = character.name, score
        result[face.shot_id] = best_name if best_score >= threshold else ""
    return result
