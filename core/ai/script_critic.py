"""Critique generated narration before voice generation."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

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


def critique_script(project: Project, provider: LLMProvider) -> List[Dict[str, Any]]:
    if not project.segments:
        raise ValueError("No segments to critique.")
    template = open(__import__("core.ai.script", fromlist=["prompt_path"]).prompt_path("script_critic.txt"), encoding="utf-8").read()
    lines = []
    for segment in project.segments:
        lines.append(
            f"SEGMENT {segment.id}\n"
            f"FACTS: {json.dumps(segment.analysis_data.get('scene_facts', {}), ensure_ascii=False)}\n"
            f"NARRATION: {segment.narration or '(empty)'}")
    prompt = (template
              .replace("{bible}", json.dumps(project.settings.get("story_bible", {}), ensure_ascii=False))
              .replace("{segments}", "\n\n".join(lines)))
    raw = provider.generate_text(
        prompt, system_prompt="You are a strict professional recap script editor.")
    result = _json_object(raw)
    issues = result.get("issues") or []
    if not isinstance(issues, list):
        issues = []
    project.settings["script_critique"] = {
        "summary": result.get("summary", ""),
        "issues": issues,
    }
    return issues
