"""Extract speech-bubble dialogue from analyzed comic panels."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.ai.base import LLMProvider
from core.project import Dialogue, Project

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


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


def extract_panel_dialogues(project: Project, provider: LLMProvider) -> int:
    """Read visible speech-bubble text; never invent dialogue."""
    if not project.segments:
        return 0
    found = 0
    for segment in project.segments:
        path = segment.visual.file
        if not path:
            continue
        prompt = (
            "Transcribe every speech bubble and caption in this comic panel "
            "verbatim. Do not describe the art. Do not guess. If there is no "
            'readable text, return {"lines": []}. Return JSON only: '
            '{"lines":[{"speaker":"unknown","text":"..."}]}'
        )
        try:
            raw = provider.generate_with_images(
                prompt, [path],
                system_prompt="You are a precise comic OCR transcriber.")
            data = _parse(raw)
            lines = data.get("lines", [])
            texts: List[str] = []
            for line in lines:
                if isinstance(line, dict):
                    value = str(line.get("text", "")).strip()
                    if value:
                        texts.append(value)
                elif isinstance(line, str) and line.strip():
                    texts.append(line.strip())
            segment.dialogue = [
                Dialogue(start=0.0, end=max(0.5, float(segment.visual.end)),
                         text=text)
                for text in texts
            ]
            if texts:
                found += 1
        except Exception:
            continue
    project.settings["dialogue_extraction"] = True
    return found
