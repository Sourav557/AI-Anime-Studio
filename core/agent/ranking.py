"""Rank alternative agent plans without trusting a prose judge."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from core.agent.tools import apply_patch


def desired_duration(prompt: str) -> float | None:
    match = re.search(
        r"(?:under|below|less than|shorter than)\s+(\d+(?:\.\d+)?)\s*"
        r"(?:s|sec|secs|second|seconds)", (prompt or "").lower())
    if not match:
        return None
    try:
        return max(3.0, float(match.group(1)))
    except ValueError:
        return None


@dataclass
class PlanScore:
    plan: Dict[str, Any]
    score: float
    errors: int
    duration: float
    changes: int
    wanted: float | None
    dropped_face: float
    reasons: List[str]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score, "errors": self.errors,
            "duration": self.duration, "changes": self.changes,
            "desired": self.wanted, "dropped_face": self.dropped_face,
            "reasons": self.reasons,
            "summary": self.plan.get("summary", ""),
        }


def score_plan(plan: Dict[str, Any], timeline, project=None,
               desired: float | None = None,
               visual: Dict[str, Any] | None = None) -> PlanScore:
    patch = apply_patch(timeline, plan.get("steps", []),
                        continue_on_error=True)
    errors = len(patch.errors)
    duration = float(getattr(patch.timeline, "duration", 0.0) or 0.0)
    score = 10.0
    reasons: List[str] = []
    if errors:
        score -= min(8.0, 4.0 * errors)
        reasons.append(f"{errors} tool error(s)")
    if desired is not None:
        delta = abs(duration - desired)
        score -= min(5.0, delta / max(1.0, desired) * 5.0)
        if delta > 0.75:
            reasons.append(
                f"duration {duration:.1f}s vs target {desired:.1f}s")
    dropped_face = 0.0
    # Preserve face-bearing clips where possible.
    if visual and visual.get("frames"):
        faces = {int(item.get("clip_id")): float(
            item.get("face_ratio", 0.0))
            for item in visual.get("frames", [])
            if item.get("clip_id") is not None}
        if faces:
            remaining = {
                int(getattr(clip, "id", 0)): clip
                for clip in patch.timeline.clips}
            lost = sum(value for clip_id, value in faces.items()
                       if clip_id not in remaining and value > 0.02)
            if lost > 0:
                dropped_face = lost
                score -= min(2.0, lost * 2.0)
                reasons.append("dropped face-bearing clips")
    changes = len(patch.changes)
    if changes == 0 and desired is not None:
        score -= 1.0
        reasons.append("no changes for a target request")
    return PlanScore(
        plan=plan, score=round(max(0.0, score), 3), errors=errors,
        duration=round(duration, 2), changes=changes, wanted=desired,
        dropped_face=round(dropped_face, 4), reasons=reasons)


def rank_plans(plans: List[Dict[str, Any]], timeline, prompt: str,
               project=None, visual: Dict[str, Any] | None = None,
               ranker=None) -> Tuple[Dict[str, Any], List[PlanScore]]:
    desired = desired_duration(prompt)
    scored = [score_plan(plan, timeline, project, desired, visual)
              for plan in plans]
    if ranker is not None:
        for item in scored:
            item.score += ranker.predict(item.as_dict())
            item.score = round(item.score, 3)
    scored.sort(key=lambda item: (-item.score, item.errors, item.changes))
    return scored[0].plan, scored
