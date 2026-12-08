"""Planner prompt construction and JSON parsing for the recap agent."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.agent.skills import skill_brief
from core.agent.tools import TOOL_NAMES, tool_catalog


class PlanError(ValueError):
    """Raised when the planner returns an unusable plan."""


PLANNER_SYSTEM = f"""You are a senior recap video editor.
You edit an existing timeline; you never generate stock footage.
Every cut must serve emotion first, then story, rhythm, eye trace,
screen direction and spatial continuity.
Prefer few, deliberate edits. Preserve performance and reaction shots.
Never invent clip IDs. Only use IDs present in the timeline.
Respect every constraint in the ledger.
The current USER REQUEST outranks learned preferences. Learned preferences are
defaults for ambiguous choices. If the user explicitly asks for something that
conflicts with a learned preference, obey the user, note the conflict in
"message", and do not silently substitute a different edit.

PROFESSIONAL EDITING SKILLS:
{skill_brief()}

Return JSON only, in this exact shape:
{{"summary": "...", "message": "...", "steps": [{{"tool": "...", "args": {{...}}}}]}}
Do not wrap the JSON in markdown.
"""


def _segment_context(project, timeline) -> List[Dict[str, Any]]:
    """Map project segments to real timeline timing, not source-art timing."""
    rows = []
    clips = list(getattr(timeline, "clips", []) or [])
    for segment in (getattr(project, "segments", []) or [])[:80]:
        segment_id = getattr(segment, "id", None)
        clip = next((item for item in clips
                     if getattr(getattr(item, "original_segment", None),
                                "id", None) == segment_id
                     and getattr(item, "role", "") == "video"), None)
        if clip is None:
            continue
        rows.append({
            "start": round(float(getattr(clip, "start", 0.0)), 3),
            "end": round(float(getattr(clip, "end", 0.0)), 3),
            "narration": str(getattr(segment, "narration", "") or "")[:300],
        })
    return rows


def build_context(project, timeline, style: Dict[str, Any],
                  ledger: Dict[str, Any], coverage: Dict[str, Any] | None = None,
                  blueprint: Dict[str, Any] | None = None,
                  rhythm: Dict[str, Any] | None = None,
                  series_memory: Dict[str, Any] | None = None,
                  continuity: Dict[str, Any] | None = None) -> Dict[str, Any]:
    clips = []
    for clip in timeline.clips:
        clips.append({
            "clip_id": clip.id,
            "track": clip.track,
            "role": clip.role,
            "name": clip.name or clip.source_path.rsplit("\\", 1)[-1],
            "source_path": clip.source_path,
            "segment_id": getattr(
                getattr(clip, "original_segment", None), "id", None),
            "start": round(clip.start, 3),
            "duration": round(clip.duration, 3),
            "in_point": round(clip.in_point, 3),
            "speed": clip.speed,
            "text": clip.text,
            "audio_bus": clip.audio_bus,
        })
    return {
        "project": {
            "name": project.name if project is not None else "Untitled",
            "width": int((project.settings if project else {}).get("width", 1080)),
            "height": int((project.settings if project else {}).get("height", 1920)),
            "fps": int((project.settings if project else {}).get("fps", 30)),
            "duration": round(float(timeline.duration), 3),
        },
        "style": style,
        "constraints": ledger,
        "clips": clips,
        "markers": timeline.markers,
        "coverage": coverage or {},
        "blueprint": blueprint or {},
        "rhythm": rhythm or {},
        "series_memory": series_memory or {},
        "continuity": continuity or {},
        "segments": _segment_context(project, timeline),
    }


def build_prompt(user_prompt: str, context: Dict[str, Any]) -> str:
    return (
        "USER REQUEST:\n" + user_prompt.strip() + "\n\n"
        "PROJECT CONTEXT:\n" + json.dumps(context, ensure_ascii=False) + "\n\n"
        "LEARNED PREFERENCES are advisory defaults. Explicit USER REQUEST wins "
        "when they conflict; note that conflict in message.\n"
        "LEARNED PREFERENCES (accepted edits and rejected patterns):\n"
        + json.dumps(context.get("learning", {}), ensure_ascii=False) + "\n\n"
        "WEIGHTED PROJECT SKILLS (higher weight means this editor prefers it):\n"
        + json.dumps(context.get("skills", {}), ensure_ascii=False) + "\n\n"
        "Follow the story blueprint sections and rhythm plan. "
        "Prefer beats that serve the section purpose. "
        "Never cut on every musical beat. Preserve reaction shots.\n\n"
        "TOOLS:\n" + tool_catalog() + "\n"
        "Maximum 40 steps. Use absolute timeline seconds. "
        "If the request is clear, produce a complete plan. "
        "If it is impossible, return a plan with an empty steps list and "
        "explain why in message."
    )


def parse_plan(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise PlanError("Planner did not return a JSON object.")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise PlanError(f"Planner JSON is invalid: {exc}") from exc
    if not isinstance(data, dict):
        raise PlanError("Planner JSON must be an object.")
    steps = data.get("steps", [])
    if not isinstance(steps, list):
        raise PlanError("Plan steps must be a list.")
    if len(steps) > 40:
        raise PlanError("Plan has more than 40 steps.")
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict) or step.get("tool") not in TOOL_NAMES:
            raise PlanError(f"Step {index} has an unknown tool.")
        if not isinstance(step.get("args", {}), dict):
            raise PlanError(f"Step {index} args must be an object.")
    return {
        "summary": str(data.get("summary", "")),
        "message": str(data.get("message", "")),
        "steps": steps,
    }
