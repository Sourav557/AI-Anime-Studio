"""StoryCore typed data model for long-form anime recap production."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ShotRecord:
    id: str
    source: str
    start: float
    end: float
    action: str = ""
    characters: List[str] = field(default_factory=list)
    emotion: str = ""
    location: str = ""
    visual: str = ""
    brightness: float = 0.5
    sharpness: float = 0.5
    motion: float = 0.0
    quality: float = 1.0
    spoiler: float = 0.0
    scene_id: str = ""
    embedding: List[float] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "source": self.source,
            "start": round(self.start, 3), "end": round(self.end, 3),
            "action": self.action, "characters": list(self.characters),
            "emotion": self.emotion, "location": self.location,
            "visual": self.visual,
            "brightness": round(self.brightness, 3),
            "sharpness": round(self.sharpness, 3),
            "motion": round(self.motion, 3), "quality": round(self.quality, 3),
            "spoiler": round(self.spoiler, 3), "scene_id": self.scene_id,
            "embedding": list(self.embedding),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ShotRecord":
        return cls(
            str(data["id"]), str(data.get("source", "")),
            float(data.get("start", 0.0)), float(data.get("end", 0.0)),
            str(data.get("action", "")),
            [str(item) for item in data.get("characters", [])],
            str(data.get("emotion", "")), str(data.get("location", "")),
            str(data.get("visual", "")),
            float(data.get("brightness", 0.5)),
            float(data.get("sharpness", 0.5)),
            float(data.get("motion", 0.0)),
            float(data.get("quality", 1.0)),
            float(data.get("spoiler", 0.0)),
            str(data.get("scene_id", "")),
            [float(value) for value in data.get("embedding", [])])


@dataclass
class SceneRecord:
    id: str
    start: float
    end: float
    summary: str = ""
    beat: str = ""
    visual: str = ""
    characters: List[str] = field(default_factory=list)
    shot_ids: List[str] = field(default_factory=list)
    importance: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "start": round(self.start, 3),
            "end": round(self.end, 3), "summary": self.summary,
            "beat": self.beat, "visual": self.visual,
            "characters": list(self.characters),
            "shot_ids": list(self.shot_ids),
            "importance": round(self.importance, 3),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SceneRecord":
        return cls(
            str(data["id"]), float(data.get("start", 0.0)),
            float(data.get("end", 0.0)), str(data.get("summary", "")),
            str(data.get("beat", "")), str(data.get("visual", "")),
            [str(item) for item in data.get("characters", [])],
            [str(item) for item in data.get("shot_ids", [])],
            float(data.get("importance", 0.5)))


@dataclass
class CharacterRecord:
    id: str
    name: str
    aliases: List[str] = field(default_factory=list)
    description: str = ""
    appearance: List[float] = field(default_factory=list)
    voice: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "aliases": list(self.aliases),
            "description": self.description,
            "appearance": list(self.appearance), "voice": self.voice,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CharacterRecord":
        return cls(
            str(data["id"]), str(data.get("name", "")),
            [str(item) for item in data.get("aliases", [])],
            str(data.get("description", "")),
            [float(value) for value in data.get("appearance", [])],
            str(data.get("voice", "")))


@dataclass
class NarrationLine:
    id: str
    text: str
    target_seconds: float
    voice: str = ""
    emotion: str = ""
    characters: List[str] = field(default_factory=list)
    intent: str = "action"
    beat: str = ""
    shot_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "text": self.text,
            "target_seconds": round(self.target_seconds, 3),
            "voice": self.voice, "emotion": self.emotion,
            "characters": list(self.characters), "intent": self.intent,
            "beat": self.beat, "shot_id": self.shot_id,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NarrationLine":
        return cls(
            str(data["id"]), str(data.get("text", "")),
            float(data.get("target_seconds", 1.0)),
            str(data.get("voice", "")), str(data.get("emotion", "")),
            [str(item) for item in data.get("characters", [])],
            str(data.get("intent", "action")), str(data.get("beat", "")),
            str(data.get("shot_id", "")))


@dataclass
class VisualChoice:
    line_id: str
    shot_id: str
    in_point: float
    out_point: float
    speed: float = 1.0
    zoom: float = 1.0

    @property
    def duration(self) -> float:
        span = max(0.05, self.out_point - self.in_point)
        return span / max(0.25, self.speed)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line_id": self.line_id, "shot_id": self.shot_id,
            "in_point": round(self.in_point, 3),
            "out_point": round(self.out_point, 3),
            "speed": round(self.speed, 3), "zoom": round(self.zoom, 3),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VisualChoice":
        return cls(
            str(data["line_id"]), str(data["shot_id"]),
            float(data.get("in_point", 0.0)),
            float(data.get("out_point", 1.0)),
            float(data.get("speed", 1.0)),
            float(data.get("zoom", 1.0)))


@dataclass
class RecapPlan:
    lines: List[NarrationLine] = field(default_factory=list)
    choices: List[VisualChoice] = field(default_factory=list)
    title: str = ""
    aspect: str = "16:9"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title, "aspect": self.aspect,
            "lines": [line.to_dict() for line in self.lines],
            "choices": [choice.to_dict() for choice in self.choices],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RecapPlan":
        return cls(
            [NarrationLine.from_dict(item) for item in data.get("lines", [])],
            [VisualChoice.from_dict(item) for item in data.get("choices", [])],
            str(data.get("title", "")), str(data.get("aspect", "16:9")))
