"""StoryCore memory graph and scene segmentation."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from core.storycore.schema import SceneRecord, ShotRecord


class StoryMemory:
    def __init__(self, shots: Iterable[ShotRecord] = (),
                 scenes: Iterable[SceneRecord] = ()):
        self.shots = sorted(shots, key=lambda item: (item.start, item.id))
        self.scenes = sorted(scenes, key=lambda item: (item.start, item.id))
        self.by_scene: Dict[str, List[ShotRecord]] = defaultdict(list)
        self.series_bible: Dict[str, dict] = {}
        for shot in self.shots:
            self.by_scene[shot.scene_id].append(shot)

    def scene_at(self, time: float) -> Optional[SceneRecord]:
        for scene in self.scenes:
            if scene.start <= time <= scene.end:
                return scene
        return None

    def shots_for(self, characters: Iterable[str] = (),
                  emotion: str = "", exclude: Iterable[str] = ()
                  ) -> List[ShotRecord]:
        wanted = {item.lower() for item in characters}
        excluded = set(exclude)
        rows = []
        for shot in self.shots:
            if shot.id in excluded:
                continue
            names = {item.lower() for item in shot.characters}
            score = 0.0
            if wanted:
                score += 3.0 * len(wanted & names) / max(1, len(wanted))
            if emotion and emotion.lower() == shot.emotion.lower():
                score += 1.5
            score += shot.quality
            rows.append((score, shot))
        return [shot for _score, shot in sorted(
            rows, key=lambda item: (-item[0], item[1].start))]

    def to_dict(self) -> dict:
        return {"shots": [shot.to_dict() for shot in self.shots],
                "scenes": [scene.to_dict() for scene in self.scenes],
                "series_bible": self.series_bible}

    @classmethod
    def from_dict(cls, data: dict) -> "StoryMemory":
        return cls(
            [ShotRecord.from_dict(item) for item in data.get("shots", [])],
            [SceneRecord.from_dict(item) for item in data.get("scenes", [])])


def segment_scenes(shots: Iterable[ShotRecord], gap_threshold: float = 3.0,
                   max_seconds: float = 120.0) -> List[SceneRecord]:
    """Scene grouping by time gaps, character overlap and hard cap."""
    ordered = sorted(shots, key=lambda item: (item.start, item.id))
    scenes: List[SceneRecord] = []
    current: List[ShotRecord] = []

    def flush() -> None:
        if not current:
            return
        index = len(scenes) + 1
        characters = sorted({name for shot in current
                             for name in shot.characters})
        scene = SceneRecord(
            f"scene_{index:03d}", current[0].start, current[-1].end,
            summary="; ".join(shot.action for shot in current if shot.action)[:500],
            characters=characters,
            shot_ids=[shot.id for shot in current],
            importance=min(1.0, sum(shot.quality for shot in current)
                           / max(1, len(current))))
        scenes.append(scene)
        current.clear()

    for shot in ordered:
        if current:
            previous = current[-1]
            gap = shot.start - previous.end
            overlap = set(shot.characters) & set(previous.characters)
            too_long = shot.end - current[0].start > max_seconds
            if (gap > gap_threshold or too_long
                    or (not overlap and gap > 1.0
                        and shot.location != previous.location)):
                flush()
        current.append(shot)
    flush()
    for scene in scenes:
        for shot in ordered:
            if scene.start <= shot.start <= scene.end:
                shot.scene_id = scene.id
    return scenes


def merge_scene_summaries(memory: StoryMemory, beat: str,
                          character: str = "") -> str:
    rows = [scene for scene in memory.scenes
            if not beat or scene.beat == beat]
    if character:
        needle = character.lower()
        rows = [scene for scene in rows
                if needle in {item.lower() for item in scene.characters}]
    return " ".join(scene.summary for scene in rows if scene.summary)
