"""Narrative plan shared by the recap pipeline and the agent."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.ai.base import LLMProvider
from core.ai.story_bible import story_bible_text
from core.project import Project

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _fallback(project: Project) -> Dict[str, Any]:
    analyses = [
        (segment.analysis or "").strip()
        for segment in project.segments
        if (segment.analysis or "").strip()
    ]
    total = max(1, len(project.segments))
    third = max(1, total // 3)
    acts = [
        {"name": "Setup", "purpose": "Establish the world, the goal and the first obstacle.",
         "beats": list(range(1, min(third, total) + 1))},
        {"name": "Escalation", "purpose": "Raise the cost and reveal the opposing force.",
         "beats": list(range(third + 1, min(third * 2, total) + 1))},
        {"name": "Payoff", "purpose": "Force the choice and show the consequence.",
         "beats": list(range(third * 2 + 1, total + 1))},
    ]
    return {
        "hook": analyses[0] if analyses else "A choice that cannot be undone.",
        "character_arc": "The protagonist moves from reacting to choosing.",
        "acts": acts,
        "ending_question": "What will the choice cost?",
    }


def _parse(text: str) -> Dict[str, Any]:
    text = _FENCE.sub("", (text or "").strip()).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        value = json.loads(text[start:end + 1])
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def generate_story_plan(project: Project, provider: LLMProvider) -> Dict[str, Any]:
    """Create hook, character arc, acts and an ending question before writing."""
    if not project.segments:
        raise ValueError("No segments. Ingest and analyze the source first.")
    analyses = "\n".join(
        f"{index}. {segment.analysis or 'No analysis'}"
        for index, segment in enumerate(project.segments, start=1))
    prompt = f"""You are the story editor for a premium recap channel.

Build a plan the narration writer must follow. Do not describe the artwork.
Do not invent events that are not present in the analyses.

Story bible:
{story_bible_text(project)}

Analyzed beats:
{analyses}

Return exactly this JSON object:
{{"hook": "one sentence", "character_arc": "one sentence",
 "acts": [{{"name": "Setup", "purpose": "one sentence", "beats": [1, 2]}},
          {{"name": "Escalation", "purpose": "one sentence", "beats": [3, 4]}},
          {{"name": "Payoff", "purpose": "one sentence", "beats": [5, 6]}}],
 "ending_question": "one sentence"}}
"""
    try:
        raw = provider.generate_text(
            prompt, system_prompt="You are a story planner, not a captioner.")
        plan = _parse(raw)
    except Exception:
        plan = {}
    if not plan.get("acts"):
        plan = _fallback(project)
    project.settings["story_plan"] = plan
    return plan


def beat_for_segment(project: Project, index: int) -> Dict[str, Any]:
    plan = project.settings.get("story_plan") or _fallback(project)
    beat_number = index + 1
    for act in plan.get("acts", []):
        if beat_number in [int(value) for value in act.get("beats", [])]:
            return {
                "hook": plan.get("hook", ""),
                "character_arc": plan.get("character_arc", ""),
                "act": act.get("name", ""),
                "purpose": act.get("purpose", ""),
                "ending_question": plan.get("ending_question", ""),
            }
    return {
        "hook": plan.get("hook", ""),
        "character_arc": plan.get("character_arc", ""),
        "act": "Escalation",
        "purpose": "Advance the conflict and leave forward motion.",
        "ending_question": plan.get("ending_question", ""),
    }
