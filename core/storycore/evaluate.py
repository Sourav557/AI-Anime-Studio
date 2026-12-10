"""Objective evaluation and human review sheet for StoryCore recaps."""
from __future__ import annotations

import json
from pathlib import Path

RUBRIC = [
    ("hook", "Does the first 5 seconds make you want to continue?"),
    ("clarity", "Can you follow who did what and why?"),
    ("coverage", "Are the essential story beats present?"),
    ("visual_relevance", "Does each visual match the narration?"),
    ("pacing", "Does it feel too slow or too fast?"),
    ("faithfulness", "Does it avoid invented events?"),
    ("voice", "Is the narration clear and natural?"),
    ("overall", "Would you publish this recap?"),
]


def evaluate_plan(plan, memory, target_seconds: float) -> dict:
    described = {shot.id for shot in memory.shots if shot.visual}
    ids = [line.shot_id for line in plan.lines]
    referenced = [sid for sid in ids if sid in described]
    return {
        "lines": len(plan.lines),
        "described_shots": len(described),
        "referenced_described": len(referenced),
        "unique_references": len(set(referenced)),
        "coverage": round(len(referenced) / max(1, len(plan.lines)), 3),
        "timeline_seconds": round(
            sum(choice.duration for choice in plan.choices), 2),
        "target_seconds": target_seconds,
        "duration_ratio": round(
            sum(choice.duration for choice in plan.choices)
            / max(1.0, target_seconds), 3),
    }


def write_evaluation(path: str, plan, memory, target_seconds: float) -> dict:
    report = evaluate_plan(plan, memory, target_seconds)
    report["human_rubric"] = [
        {"criterion": key, "question": question, "score_1_to_5": None,
         "notes": ""} for key, question in RUBRIC]
    Path(path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
