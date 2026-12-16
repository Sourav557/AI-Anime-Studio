"""Structured story bible for recap generation."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional

from core.ai.base import LLMProvider
from core.project import Project

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _json_object(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    text = _FENCE.sub("", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        value = json.loads(text[start:end + 1])
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def default_story_bible(project: Project) -> Dict[str, Any]:
    return {
        "premise": project.settings.get("description") or project.name,
        "audience": project.settings.get("audience", "General anime fans"),
        "tone": project.settings.get("tone", "Energetic, cinematic recap"),
        "pov": project.settings.get("pov", "Third person, present tense"),
        "characters": project.cast or [],
        "relationships": [],
        "terminology": [],
        "continuity": [],
        "banned_phrases": [],
    }


def story_bible_text(project: Project) -> str:
    bible = project.settings.get("story_bible") or default_story_bible(project)
    lines = [
        f"PREMISE: {bible.get('premise', '')}",
        f"AUDIENCE: {bible.get('audience', '')}",
        f"TONE: {bible.get('tone', '')}",
        f"POV: {bible.get('pov', '')}",
    ]
    if bible.get("series") or project.settings.get("series"):
        lines.insert(0, f"SERIES: {bible.get('series') or project.settings.get('series')}")
    for key in ("characters", "relationships", "terminology", "continuity", "banned_phrases"):
        values = bible.get(key) or []
        if values:
            def _fmt(value):
                if isinstance(value, dict) and value.get("name"):
                    desc = value.get("descriptor", "")
                    return f"{value['name']} ({desc})" if desc else value["name"]
                return json.dumps(value, ensure_ascii=False) \
                    if isinstance(value, dict) else str(value)
            lines.append(f"{key.upper()}: " + "; ".join(
                _fmt(value) for value in values))
    if bible.get("characters"):
        lines.append(
            "NAMING RULE: use these character names whenever the person "
            "on screen matches the description; never bare 'a character'.")
    return "\n".join(lines)


def generate_story_bible(project: Project, provider: LLMProvider) -> Dict[str, Any]:
    if not project.segments:
        raise ValueError("No segments. Ingest and analyze the source first.")
    template = open(__import__("core.ai.script", fromlist=["prompt_path"]).prompt_path("story_bible.txt"), encoding="utf-8").read()
    beats = "\n".join(
        f"{index}. {seg.analysis or 'No analysis'}"
        for index, seg in enumerate(project.segments, start=1))
    prompt = (template
              .replace("{project}", project.name)
              .replace("{goal}", str(project.settings.get("description", "")))
              .replace("{audience}", str(project.settings.get("audience", "General anime fans")))
              .replace("{tone}", str(project.settings.get("tone", "Energetic, cinematic recap")))
              .replace("{cast}", str(project.cast or "Not specified"))
              .replace("{beats}", beats))
    raw = provider.generate_text(
        prompt, system_prompt="You are a professional story bible editor for a recap channel.")
    bible = _json_object(raw) or default_story_bible(project)
    # User-supplied series/character bible wins over model guesses:
    # the model cannot know names from pixels alone.
    existing = project.settings.get("story_bible") or {}
    for key in ("series", "characters"):
        if existing.get(key):
            bible[key] = existing[key]
    project.settings["story_bible"] = bible
    return bible


def save_story_bible(project: Project, values: Dict[str, Any]) -> Dict[str, Any]:
    bible = dict(project.settings.get("story_bible") or default_story_bible(project))
    bible.update({key: value for key, value in values.items() if value is not None})
    project.settings["story_bible"] = bible
    return bible
