"""Structured per-scene facts used by narration and critique."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from core.ai.base import LLMProvider
from core.project import Project

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _json_object(text: str) -> Dict[str, Any]:
    text = _FENCE.sub("", (text or "").strip()).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        value = json.loads(text[start:end + 1])
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def generate_scene_facts(
    project: Project,
    provider: LLMProvider,
    progress=None,
) -> int:
    if not project.segments:
        raise ValueError("No segments. Ingest and analyze the source first.")
    template = open(__import__("core.ai.script", fromlist=["prompt_path"]).prompt_path("scene_facts.txt"), encoding="utf-8").read()
    completed = 0
    for index, segment in enumerate(project.segments):
        dialogue = "\n".join(item.text for item in segment.dialogue) or "None"
        prompt = (template
                  .replace("{analysis}", segment.analysis or "No visual analysis")
                  .replace("{dialogue}", dialogue)
                  .replace("{outline}", str(project.settings.get("story_outline", ""))))
        raw = provider.generate_text(
            prompt, system_prompt="You are a meticulous scene fact extractor.")
        facts = _json_object(raw)
        if facts:
            segment.analysis_data["scene_facts"] = facts
            completed += 1
        if progress:
            progress(100.0 * (index + 1) / len(project.segments))
    return completed


def facts_for_segment(segment) -> str:
    facts = (segment.analysis_data or {}).get("scene_facts") or {}
    if not facts:
        return ""
    return json.dumps(facts, ensure_ascii=False, indent=2)
