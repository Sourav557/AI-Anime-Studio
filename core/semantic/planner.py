"""Deterministic natural-language plan builder for common edit intents."""
from __future__ import annotations

import re

from core.semantic.plan import AgentPlan, PlanStep
from core.semantic.protocol import narration_operation


_TEXT = re.compile(
    r"(?:with|to|:)\s*(?P<text>.+)$", re.IGNORECASE)
_BEAT = re.compile(r"beat[_\s-]?(?P<beat>\w+)", re.IGNORECASE)


def build_plan(project, index, intent: str,
               provider: str = "edge") -> AgentPlan:
    """Build a narration plan from a short, explicit instruction.

    Supported forms:
      replace narration in beat_2 with "new line"
      rewrite narration for Kael with "new line"
    """
    text_match = _TEXT.search(intent.strip())
    if not text_match:
        raise ValueError(
            "Instruction needs narration text after 'with', 'to' or ':'.")
    text = text_match.group("text").strip().strip('"').strip("'")
    if not text:
        raise ValueError("Narration text is empty.")

    beat_match = _BEAT.search(intent)
    beats = []
    if beat_match:
        wanted = beat_match.group("beat")
        beat_id = wanted if wanted.startswith("beat") else f"beat_{wanted}"
        beat = next((item for item in index.beats
                     if item.id == beat_id), None)
        if beat is None:
            raise KeyError(f"unknown beat: {beat_id}")
        beats = [beat]
    else:
        entity_ids = {entity.id for entity in index.entities.values()
                      if entity.name.lower() in intent.lower()}
        wanted_shots = {
            shot.id for shot in index.shots
            if entity_ids & set(shot.entity_ids)
        }
        beats = [beat for beat in index.beats
                 if wanted_shots & set(beat.shot_ids)]

    if not beats:
        beats = list(index.beats)
    if not beats:
        raise ValueError("No beats available to edit.")

    plan = AgentPlan(intent=intent.strip(), created_by="planner")
    for beat in beats:
        plan.steps.append(PlanStep(narration_operation(
            project, index, beat.id, text, provider=provider)))
    return plan
