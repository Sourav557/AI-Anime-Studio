"""Named face identity matching boundary.

An embedding backend (InsightFace/ArcFace) supplies vectors; this module does
the matching, thresholding and series-bible naming.
"""
from __future__ import annotations

from pathlib import Path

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


def cluster_faces(faces, threshold: float = 0.45):
    """Greedy cosine clustering of ArcFace embeddings."""
    clusters = []
    for face in faces:
        best, score = None, 0.0
        for cluster in clusters:
            sim = _cosine(face.embedding, cluster[0].embedding)
            if sim > score:
                best, score = cluster, sim
        if best is not None and score >= threshold:
            best.append(face)
        else:
            clusters.append([face])
    return clusters


def label_clusters(clusters, memory, cast, threshold: float = 0.45):
    """Label face clusters from scene text and cast names (heuristic)."""
    names = {character.id: character.name for character in cast}
    by_shot = {shot.id: shot for shot in memory.shots}
    result = {}
    for index, cluster in enumerate(clusters):
        votes = {}
        for face in cluster:
            shot = by_shot.get(face.shot_id)
            if shot is None:
                continue
            for char_id in shot.characters:
                name = names.get(char_id, char_id)
                votes[name] = votes.get(name, 0) + 1
        label = max(votes, key=votes.get) if votes else f"Character {index + 1}"
        for face in cluster:
            result[face.shot_id] = label
    return result


class CharacterLabelBank:
    """Persistent named centroids for cross-episode identity matching."""
    def __init__(self, path: str):
        self.path = Path(path)
        self.rows = {}
        if self.path.is_file():
            import json
            self.rows = json.loads(self.path.read_text(encoding="utf-8"))

    def add(self, name: str, embedding: List[float]) -> None:
        self.rows[name] = list(embedding)

    def save(self) -> None:
        import json
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.rows), encoding="utf-8")

    def match(self, embedding: List[float], threshold: float = 0.5) -> str:
        best, score = "", 0.0
        for name, centroid in self.rows.items():
            value = _cosine(embedding, centroid)
            if value > score:
                best, score = name, value
        return best if score >= threshold else ""
