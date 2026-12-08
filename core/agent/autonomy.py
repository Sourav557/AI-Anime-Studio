"""Autonomy confidence gate.

An edit is applied automatically only when execution, candidate confidence,
scope and export quality are all acceptable. Otherwise the agent escalates to
human review.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AutonomyDecision:
    auto: bool
    confidence: float
    reasons: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"auto": self.auto, "confidence": round(self.confidence, 3),
                "reasons": list(self.reasons)}


def assess(result, provider_name: str = "",
           qc_ok: bool | None = None,
           clip_count: int | None = None,
           max_change_ratio: float = 0.35) -> AutonomyDecision:
    issues = list(getattr(result, "issues", []) or [])
    errors = [issue for issue in issues
              if issue.get("severity") == "error"]
    changes = len(getattr(result, "changes", []) or [])
    total_clips = int(clip_count or 0)
    reasons: List[str] = []
    confidence = 1.0
    if errors:
        reasons.append(f"{len(errors)} execution error(s)")
        confidence -= 0.6
    if provider_name in ("mock", ""):
        reasons.append("provider is mock/unknown")
        confidence -= 0.5
    if qc_ok is False:
        reasons.append("export QC failed")
        confidence -= 0.6
    if total_clips and changes > total_clips * max_change_ratio:
        reasons.append("change scope exceeds 35% of clips")
        confidence -= 0.25
    candidates = list(getattr(result, "candidate_scores", []) or [])
    if len(candidates) > 1:
        try:
            top = float(candidates[0].get("score", 0))
            second = float(candidates[1].get("score", 0))
            if abs(top - second) < 0.5:
                reasons.append("candidate scores are too close")
                confidence -= 0.25
        except (TypeError, ValueError):
            confidence -= 0.1
            reasons.append("candidate scores unreadable")
    confidence = max(0.0, min(1.0, confidence))
    auto = (not reasons and confidence >= 0.75
            and not errors and qc_ok is not False)
    return AutonomyDecision(auto=auto, confidence=confidence,
                            reasons=reasons)
