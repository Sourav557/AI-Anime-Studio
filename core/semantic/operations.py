"""Typed, auditable operations over the semantic index."""
from __future__ import annotations

from dataclasses import dataclass, field

from core.semantic.model import SemanticIndex


@dataclass
class Change:
    label: str
    affected: list[str] = field(default_factory=list)
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.affected

    def inverse(self) -> "Change":
        return Change(self.label, list(self.affected),
                      dict(self.after), dict(self.before))


def find_entity_shots(index: SemanticIndex, name_or_id: str) -> list:
    key = name_or_id.strip().lower()
    entity_id = key if key in index.entities else next(
        (entity.id for entity in index.entities.values()
         if entity.name.lower() == key), "")
    if not entity_id:
        return []
    return index.shots_for_entity(entity_id)


def shots_between(index: SemanticIndex, start: float, end: float) -> list:
    return [shot for shot in index.shots
            if shot.start < end and shot.end > start]


def beats_by_emotion(index: SemanticIndex, emotion: str) -> list:
    wanted = emotion.strip().lower()
    return [beat for beat in index.beats
            if beat.emotion.strip().lower() == wanted]


def replace_beat_narration(project, index: SemanticIndex, beat_id: str,
                           text: str) -> Change:
    beat = next((item for item in index.beats if item.id == beat_id), None)
    if beat is None:
        raise KeyError(f"unknown beat: {beat_id}")
    segment_by_shot = {}
    for segment in getattr(project, "segments", []) or []:
        segment_by_shot[f"shot_{segment.id}"] = segment
    change = Change(f"Replace narration for {beat_id}")
    for shot_id in beat.shot_ids:
        segment = segment_by_shot.get(shot_id)
        if segment is None:
            continue
        change.before[str(segment.id)] = segment.narration
        segment.narration = text
        change.after[str(segment.id)] = text
        change.affected.append(str(segment.id))
    return change
