"""Rewrite an already-analyzed episode as one continuous story."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.ai.base import LLMProvider
from core.ai.story_plan import beat_for_segment
from core.project import Project

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _parse(text: str) -> List[Dict[str, Any]]:
    text = _FENCE.sub("", (text or "").strip()).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []
    rows = value.get("segments") if isinstance(value, dict) else None
    return rows if isinstance(rows, list) else []


def rewrite_episode(project: Project, provider: LLMProvider,
                    chunk_size: int = 8) -> int:
    """Rewrite all narration in ordered chunks so every segment is covered."""
    if not project.segments:
        raise ValueError("No segments to rewrite.")
    changed = 0
    previous = ""
    plan = json.dumps(project.settings.get("story_plan", {}), ensure_ascii=False)
    outline = project.settings.get("story_outline", "")
    for offset in range(0, len(project.segments), chunk_size):
        chunk = project.segments[offset:offset + chunk_size]
        rows = []
        for index, segment in enumerate(chunk, start=offset):
            budget = max(6, int(segment.word_budget or 15))
            beat = beat_for_segment(project, index)
            dialogue = " / ".join(
                item.text for item in segment.dialogue if item.text)
            rows.append(
                f"{segment.id}. [{beat['act']}] "
                f"{segment.analysis or 'No analysis'} "
                f"| dialogue: {dialogue or '(none)'} "
                f"| current: {segment.narration or '(empty)'} "
                f"| max {budget} words")
        prompt = f"""You are the head writer for a premium manhwa recap channel.

Rewrite this section of ONE continuous episode. Do not describe artwork,
text or posters. Do not invent events that are not in the analyses.

Series: {project.settings.get('description', '')}
Main cast: {project.cast or 'Not supplied'}
Use character names, especially Ji-u. Never call him "the adventurer",
"the player" or "our hero" when Ji-u is known.

Story plan:
{plan}

Outline:
{outline}

Previous section:
{previous or 'Beginning of the episode.'}

Beats:
{chr(10).join(rows)}

Rules:
- Connect to the previous section and end with forward motion.
- Use the real dialogue to identify speakers and consequences.
- Write complete spoken sentences of 10-16 words, not noun fragments.
- Vary sentence openings. Never repeat the same emotion word consecutively.
- Use concrete character actions, costs and consequences.
- Sound like a story recap narrator, not an image captioner.
- Respect each segment's word limit.
- Return only JSON:
{{"segments":[{{"id":1,"narration":"..."}}]}}
"""
        raw = provider.generate_text(
            prompt, system_prompt="You are a senior recap story editor.")
        parsed = _parse(raw)
        by_id = {int(row.get("id", 0)): str(row.get("narration", "")).strip()
                 for row in parsed if isinstance(row, dict)}
        ordered = [str(row.get("narration", "")).strip()
                   for row in parsed if isinstance(row, dict)]
        for position, segment in enumerate(chunk):
            text = by_id.get(segment.id, "")
            if not text and position < len(ordered):
                text = ordered[position]
            if not text:
                continue
            limit = max(6, int(segment.word_budget or 15))
            words = text.split()
            if len(words) > int(limit * 1.2):
                text = " ".join(words[:int(limit * 1.2)])
            segment.narration = text
            changed += 1
        previous = " ".join(
            segment.narration for segment in chunk if segment.narration)
    repairs = []
    previous_text = ""
    for segment in project.segments:
        words = segment.narration.split()
        duplicate = (segment.narration.strip().lower()
                     == previous_text.strip().lower())
        if len(words) < 8 or duplicate:
            repairs.append(segment)
        previous_text = segment.narration
    if repairs:
        rows = "\n".join(
            f"{segment.id}. {segment.analysis or 'No analysis'} "
            f"| current: {segment.narration}"
            for segment in repairs)
        repair_prompt = f"""Rewrite these recap lines as complete, spoken
sentences of 10-16 words. Keep Ji-u's name. Do not repeat a line. Do not
describe the artwork. Return only JSON:
{{"segments":[{{"id":1,"narration":"..."}}]}}

{rows}
"""
        raw = provider.generate_text(
            repair_prompt, system_prompt="You are a senior recap story editor.")
        parsed = _parse(raw)
        ordered = [str(row.get("narration", "")).strip()
                   for row in parsed if isinstance(row, dict)]
        by_id = {int(row.get("id", 0)): str(row.get("narration", "")).strip()
                 for row in parsed if isinstance(row, dict)}
        for position, segment in enumerate(repairs):
            text = by_id.get(segment.id, "")
            if not text and position < len(ordered):
                text = ordered[position]
            if text:
                segment.narration = text
                changed += 1
    project.settings["episode_rewrite"] = True
    return changed
