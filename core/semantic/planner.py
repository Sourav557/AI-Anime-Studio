"""Deterministic natural-language plan builder for common edit intents."""
from __future__ import annotations

import re

from core.semantic.plan import AgentPlan, PlanStep
from core.semantic.protocol import (
    narration_operation, reframe_operation, short_operation,
)


_TEXT = re.compile(
    r"(?:with|to|:)\s*(?P<text>.+)$", re.IGNORECASE)
_BEAT = re.compile(r"beat[_\s-]?(?P<beat>\d+)", re.IGNORECASE)


def build_plan(project, index, intent: str,
               provider: str = "edge",
               translator=None) -> AgentPlan:
    """Build a narration plan from a short, explicit instruction.

    Supported forms:
      replace narration in beat_2 with "new line"
      rewrite narration for Kael with "new line"
    """
    if "translate" in intent.lower():
        if translator is None:
            raise ValueError("No translation provider configured.")
        language_match = re.search(
            r"(?:to|into)\s+([A-Za-z][A-Za-z ]+)", intent, re.IGNORECASE)
        language = (language_match.group(1).strip()
                    if language_match else "English")
        from core.ai.translate import translation_operation
        matches = list(_BEAT.finditer(intent))
        by_id = {beat.id: beat for beat in index.beats}
        beats = []
        if matches:
            for match in matches:
                beat_id = f"beat_{match.group('beat')}"
                beat = by_id.get(beat_id)
                if beat is None:
                    raise KeyError(f"unknown beat: {beat_id}")
                beats.append(beat)
        else:
            beats = list(index.beats)
        plan = AgentPlan(intent=intent.strip(), created_by="planner")
        for beat in beats:
            ids = [shot.replace("shot_", "") for shot in beat.shot_ids]
            operation = translation_operation(
                project, translator, language, ids)
            plan.steps.append(PlanStep(operation))
        return plan

    if "reframe" in intent.lower():
        aspect_match = re.search(r"(9:16|1:1|4:5)", intent)
        aspect = aspect_match.group(1) if aspect_match else "9:16"
        matches = list(_BEAT.finditer(intent))
        shot_matches = re.findall(r"shot[_\s-]?(\d+)", intent,
                                  re.IGNORECASE)
        plan = AgentPlan(intent=intent.strip(), created_by="planner")
        if matches:
            by_id = {beat.id: beat for beat in index.beats}
            for match in matches:
                beat_id = f"beat_{match.group('beat')}"
                beat = by_id.get(beat_id)
                if beat is None:
                    raise KeyError(f"unknown beat: {beat_id}")
                for shot_id in beat.shot_ids:
                    plan.steps.append(PlanStep(
                        reframe_operation(shot_id, aspect)))
        elif shot_matches:
            for value in shot_matches:
                plan.steps.append(PlanStep(
                    reframe_operation(f"shot_{value}", aspect)))
        else:
            raise ValueError("A reframe instruction needs a beat or shot.")
        return plan

    if "short" in intent.lower():
        matches = list(_BEAT.finditer(intent))
        if not matches:
            raise ValueError("A Short instruction needs a beat number.")
        by_id = {beat.id: beat for beat in index.beats}
        plan = AgentPlan(intent=intent.strip(), created_by="planner")
        for match in matches:
            beat_id = f"beat_{match.group('beat')}"
            if beat_id not in by_id:
                raise KeyError(f"unknown beat: {beat_id}")
            plan.steps.append(PlanStep(short_operation(beat_id)))
        return plan

    text_match = _TEXT.search(intent.strip())
    if not text_match:
        raise ValueError(
            "Instruction needs narration text after 'with', 'to' or ':'.")
    text = text_match.group("text").strip().strip('"').strip("'")
    if not text:
        raise ValueError("Narration text is empty.")

    beat_matches = list(_BEAT.finditer(intent))
    beats = []
    if beat_matches:
        wanted_ids = []
        for match in beat_matches:
            wanted = match.group("beat")
            wanted_ids.append(
                wanted if wanted.startswith("beat") else f"beat_{wanted}")
        by_id = {beat.id: beat for beat in index.beats}
        missing = [beat_id for beat_id in wanted_ids
                   if beat_id not in by_id]
        if missing:
            raise KeyError(f"unknown beat: {missing[0]}")
        beats = [by_id[beat_id] for beat_id in dict.fromkeys(wanted_ids)]
    elif "all beat" in intent.lower():
        beats = list(index.beats)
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

