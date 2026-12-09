"""Candidate edit generation and selection.

The director builds several editorial directions, scores each plan against the
timeline, and returns the best candidate. A tie or near-tie is escalated rather
than silently guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.agent.ranking import PlanScore, rank_plans


DIRECTIONS = (
    ("balanced", "Preserve story clarity and keep a balanced pace."),
    ("hook", "Open on the strongest hook and tighten the first 15 seconds."),
    ("emotional", "Protect reaction shots and emotional beats over speed."),
    ("faithful", "Make only safe, necessary cuts and preserve continuity."),
)


@dataclass
class Candidate:
    label: str
    prompt: str
    plan: Dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    reasons: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"label": self.label, "prompt": self.prompt,
                "score": self.score, "reasons": self.reasons,
                "summary": self.plan.get("summary", "")}


def candidate_prompts(prompt: str) -> List[tuple]:
    base = str(prompt).strip()
    return [(label, f"{base} {direction}".strip())
            for label, direction in DIRECTIONS]


def build_candidates(provider, prompt: str, context: Dict[str, Any],
                     timeline, project=None,
                     visual: Optional[Dict[str, Any]] = None) -> List[Candidate]:
    rows = []
    for label, candidate_prompt in candidate_prompts(prompt):
        plan = provider.plan_edit(candidate_prompt, context)
        rows.append(Candidate(label=label, prompt=candidate_prompt,
                              plan=plan))
    if not rows:
        return []
    best, scores = rank_plans(
        [row.plan for row in rows], timeline, prompt, project, visual)
    by_plan = {id(score.plan): score for score in scores}
    for row in rows:
        score = by_plan.get(id(row.plan))
        if score is not None:
            row.score = score.score
            row.reasons = list(score.reasons)
    winner = next((row for row in rows if row.plan is best), None)
    if winner is None:
        winner = max(rows, key=lambda row: row.score)
    return [winner] + [row for row in rows if row is not winner]


def choose_candidate(provider, prompt: str, context: Dict[str, Any],
                     timeline, project=None,
                     visual: Optional[Dict[str, Any]] = None
                     ) -> tuple[Candidate, List[Candidate]]:
    rows = build_candidates(provider, prompt, context, timeline,
                            project, visual)
    if not rows:
        raise ValueError("No candidate plans were produced.")
    return rows[0], rows
