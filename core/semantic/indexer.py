"""Build and persist a semantic index from the project model."""
from __future__ import annotations

from core.semantic.model import (
    Beat, Entity, Evidence, Relation, SemanticIndex, Shot,
)


def build_semantic_index(project) -> SemanticIndex:
    index = SemanticIndex()
    for cast in getattr(project, "cast", []) or []:
        if isinstance(cast, dict):
            name = str(cast.get("name", "") or "").strip()
            description = str(cast.get("description", "") or "")
        else:
            name = str(getattr(cast, "name", "") or "").strip()
            description = str(getattr(cast, "description", "") or "")
        if not name:
            continue
        entity_id = name.lower().replace(" ", "_")
        index.add_entity(Entity(entity_id, name, "character",
                                {"description": description}))

    for segment in getattr(project, "segments", []) or []:
        visual = segment.visual
        start = float(visual.start or 0.0)
        end = float(visual.end or start + 1.0)
        source = visual.file or ""
        entity_ids = []
        analysis = str(getattr(segment, "analysis", "") or "")
        for entity in index.entities.values():
            if entity.name.lower() in analysis.lower():
                entity_ids.append(entity.id)
        shot = Shot(
            f"shot_{segment.id}", start, max(start, end),
            entity_ids, analysis or getattr(segment, "narration", "") or "",
            [Evidence(source, start, end, 1.0)] if source else [])
        index.add_shot(shot)
        for entity_id in entity_ids:
            index.add_relation(Relation(
                f"rel_{entity_id}_{shot.id}", entity_id, shot.id,
                "appears_in", list(shot.evidence)))
        if len(index.shots) > 1:
            previous = index.shots[-2]
            index.add_relation(Relation(
                f"rel_{previous.id}_{shot.id}", previous.id, shot.id,
                "follows", list(shot.evidence)))

    for chunk_start in range(0, len(index.shots), 5):
        shots = index.shots[chunk_start:chunk_start + 5]
        if not shots:
            continue
        beat = Beat(
            f"beat_{chunk_start // 5 + 1}", [shot.id for shot in shots],
            "; ".join(shot.description for shot in shots if shot.description)[:500],
            "")
        index.beats.append(beat)
        for shot in shots:
            index.add_relation(Relation(
                f"rel_{beat.id}_{shot.id}", beat.id, shot.id,
                "contains", list(shot.evidence)))
    return index


def store_semantic_index(project, index: SemanticIndex) -> None:
    project.settings["semantic_index"] = index.to_dict()


def load_semantic_index(project) -> SemanticIndex:
    data = (getattr(project, "settings", {}) or {}).get("semantic_index")
    if not isinstance(data, dict):
        return SemanticIndex()
    return SemanticIndex.from_dict(data)
