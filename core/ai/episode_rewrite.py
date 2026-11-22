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
            rows.append(
                f"{segment.id}. [{beat['act']}] "
                f"{segment.analysis or 'No analysis'} "
                f"| current: {segment.narration or '(empty)'} "
                f"| max {budget} words")
        prompt = f"""You are the head writer for a premium manhwa recap channel.

Rewrite this section of ONE continuous episode. Do not describe artwork,
text or posters. Do not invent events that are not in the analyses.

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
- Vary sentence openings. Never repeat the same emotion word consecutively.
- Use concrete character actions, costs and consequences.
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
    project.settings["episode_rewrite"] = True
    return changed
