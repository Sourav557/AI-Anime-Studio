"""Semantic index: shots, entities, beats and evidence.

The index is a queryable layer over media, not a replacement for the timeline.
Every assertion can point to a source range so AI operations remain auditable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Evidence:
    source: str
    start: float
    end: float
    confidence: float = 1.0

    def to_dict(self) -> dict:
        return {"source": self.source, "start": round(self.start, 3),
                "end": round(self.end, 3),
                "confidence": round(self.confidence, 3)}

    @classmethod
    def from_dict(cls, data: dict) -> "Evidence":
        return cls(str(data.get("source", "")),
                   float(data.get("start", 0.0)),
                   float(data.get("end", 0.0)),
                   float(data.get("confidence", 1.0)))


@dataclass
class Entity:
    id: str
    name: str
    kind: str = "character"
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind,
                "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict) -> "Entity":
        return cls(str(data["id"]), str(data.get("name", "")),
                   str(data.get("kind", "character")),
                   dict(data.get("attributes", {})))


@dataclass
class Shot:
    id: str
    start: float
    end: float
    entity_ids: list[str] = field(default_factory=list)
    description: str = ""
    evidence: list[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.id, "start": round(self.start, 3),
                "end": round(self.end, 3),
                "entity_ids": list(self.entity_ids),
                "description": self.description,
                "evidence": [item.to_dict() for item in self.evidence]}

    @classmethod
    def from_dict(cls, data: dict) -> "Shot":
        return cls(str(data["id"]), float(data.get("start", 0.0)),
                   float(data.get("end", 0.0)),
                   list(data.get("entity_ids", [])),
                   str(data.get("description", "")),
                   [Evidence.from_dict(item)
                    for item in data.get("evidence", [])])


@dataclass
class Beat:
    id: str
    shot_ids: list[str] = field(default_factory=list)
    summary: str = ""
    emotion: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "shot_ids": list(self.shot_ids),
                "summary": self.summary, "emotion": self.emotion}

    @classmethod
    def from_dict(cls, data: dict) -> "Beat":
        return cls(str(data["id"]), list(data.get("shot_ids", [])),
                   str(data.get("summary", "")),
                   str(data.get("emotion", "")))


@dataclass
class Relation:
    id: str
    source: str
    target: str
    kind: str
    evidence: list[Evidence] = field(default_factory=list)
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"id": self.id, "source": self.source,
                "target": self.target, "kind": self.kind,
                "evidence": [item.to_dict() for item in self.evidence],
                "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict) -> "Relation":
        return cls(str(data["id"]), str(data.get("source", "")),
                   str(data.get("target", "")), str(data.get("kind", "")),
                   [Evidence.from_dict(item)
                    for item in data.get("evidence", [])],
                   dict(data.get("attributes", {})))


@dataclass
class SemanticIndex:
    version: int = 1
    entities: dict[str, Entity] = field(default_factory=dict)
    shots: list[Shot] = field(default_factory=list)
    beats: list[Beat] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)

    def add_entity(self, entity: Entity) -> None:
        self.entities[entity.id] = entity

    def add_shot(self, shot: Shot) -> None:
        self.shots.append(shot)
        self.shots.sort(key=lambda item: item.start)

    def add_relation(self, relation: Relation) -> None:
        if not any(item.id == relation.id for item in self.relations):
            self.relations.append(relation)

    def relations_for(self, node_id: str) -> list[Relation]:
        return [item for item in self.relations
                if node_id in (item.source, item.target)]

    def neighbors(self, node_id: str) -> list[str]:
        found = []
        for item in self.relations_for(node_id):
            neighbor = (item.target if item.source == node_id
                        else item.source)
            if neighbor not in found:
                found.append(neighbor)
        return found

    def shots_at(self, time: float) -> list[Shot]:
        return [shot for shot in self.shots
                if shot.start <= time < shot.end]

    def shots_for_entity(self, entity_id: str) -> list[Shot]:
        return [shot for shot in self.shots
                if entity_id in shot.entity_ids]

    def to_dict(self) -> dict:
        return {"version": self.version,
                "entities": [item.to_dict()
                             for item in self.entities.values()],
                "shots": [item.to_dict() for item in self.shots],
                "beats": [item.to_dict() for item in self.beats],
                "relations": [item.to_dict() for item in self.relations]}

    @classmethod
    def from_dict(cls, data: dict) -> "SemanticIndex":
        index = cls(version=int(data.get("version", 1)))
        for item in data.get("entities", []):
            entity = Entity.from_dict(item)
            index.add_entity(entity)
        for item in data.get("shots", []):
            index.add_shot(Shot.from_dict(item))
        index.beats = [Beat.from_dict(item)
                       for item in data.get("beats", [])]
        index.relations = [Relation.from_dict(item)
                           for item in data.get("relations", [])]
        return index
