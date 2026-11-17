"""Frame-grounded visual critic for agent edits."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

CRITIC_SYSTEM = """You are an independent senior editor reviewing a recap cut.
Do not defend the previous plan. Judge the result.
Use this order: emotion, story, rhythm, eye trace, screen direction,
spatial continuity. Prefer preserving performance and reaction shots.
Return JSON only:
{"scores": {"emotion": 0-10, "story": 0-10, "rhythm": 0-10,
 "eye_trace": 0-10, "screen_direction": 0-10, "spatial": 0-10},
 "verdict": "pass" or "revise",
 "issues": [{"severity": "error"|"warning", "code": "...",
             "message": "..."}],
 "suggestions": ["..."]}
"""


@dataclass
class CriticResult:
    scores: Dict[str, float] = field(default_factory=dict)
    verdict: str = "pass"
    issues: List[Dict[str, str]] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    raw: str = ""
    backend: str = "vision"

    @property
    def weighted(self) -> float:
        weights = {
            "emotion": 0.51, "story": 0.23, "rhythm": 0.10,
            "eye_trace": 0.07, "screen_direction": 0.05,
            "spatial": 0.04,
        }
        total = sum(self.scores.get(name, 0.0) * weight
                    for name, weight in weights.items())
        return round(total, 2)


def parse_critic(text: str) -> CriticResult:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Critic did not return a JSON object.")
    data = json.loads(text[start:end + 1])
    scores = {}
    for key, value in (data.get("scores") or {}).items():
        try:
            scores[str(key)] = max(0.0, min(10.0, float(value)))
        except (TypeError, ValueError):
            continue
    issues = []
    for issue in data.get("issues") or []:
        if isinstance(issue, dict):
            issues.append({
                "severity": str(issue.get("severity", "warning")),
                "code": str(issue.get("code", "critic")),
                "message": str(issue.get("message", "")),
            })
    verdict = str(data.get("verdict", "pass")).lower()
    if verdict not in ("pass", "revise"):
        verdict = "pass"
    return CriticResult(
        scores=scores,
        verdict=verdict,
        issues=issues,
        suggestions=[str(item) for item in (data.get("suggestions") or [])],
        raw=text,
    )


def critique_frames(provider, frame_paths: List[str],
                    context: Dict[str, Any]) -> CriticResult:
    if not frame_paths:
        raise ValueError("No frames supplied to critic.")
    prompt = (
        "Review these frames from the cut. Context:\n"
        + json.dumps(context, ensure_ascii=False)
        + "\nBe strict. A recap must hook immediately, preserve story clarity "
          "and avoid mechanical cutting."
    )
    raw = provider.generate_with_images(
        prompt, frame_paths, system_prompt=CRITIC_SYSTEM)
    try:
        return parse_critic(raw)
    except (ValueError, json.JSONDecodeError):
        repaired = provider.generate_text(
            "Convert this critic response into valid JSON only, preserving "
            "the verdict, scores, issues and suggestions:\n" + raw,
            system_prompt=CRITIC_SYSTEM)
        return parse_critic(repaired)
