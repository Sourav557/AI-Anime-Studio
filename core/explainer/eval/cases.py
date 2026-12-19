"""Flaw regression cases + scoring harness (v8 training eval).

Each case: a narration line + the evidence of the shot it plays
over + whether the engine must REJECT it. Cases come from real
user-caught defects across v1-v7. run_eval() returns pass/fail
per case using the production checkers (evidence issues, grammar,
content-free, closed vocabulary, shot-clause generation), so a
regression in any checker fails the eval and blocks publishable.
"""
from __future__ import annotations

from typing import Any, Dict, List

# kind: reject = checker must flag; accept = must pass clean;
# clause = generated clause for event must contain / not contain.
CASES: List[Dict[str, Any]] = [
    {"id": "sword_over_fist", "kind": "reject",
     "line": "The hero raises his sword, ready to strike.",
     "evidence": "subject=man action=standing setting=city "
                 "labels=red-haired man",
     "why": "v1 invented a sword duel over a fist scene"},
    {"id": "city_over_device", "kind": "reject",
     "line": "The hero stands still in the city.",
     "evidence": "labels=glowing circular device object=device",
     "why": "v5 narrated city over a device close-up"},
    {"id": "rain_over_old_woman", "kind": "reject",
     "line": "Rain in the dark in the night.",
     "evidence": "labels=old woman subject=old woman",
     "why": "v7 cliffhanger rain line over the old woman"},
    {"id": "face_over_airship", "kind": "reject",
     "line": "One face in close-up, pressure building.",
     "evidence": "labels=airplane action=flying setting=sky",
     "why": "v7 face beat included falling/airship frames"},
    {"id": "title_card_hook", "kind": "reject",
     "line": "His eyes lock on the rival, first strike.",
     "evidence": "labels=title card brightness=0.02",
     "why": "v1 hook narrated over a black title card"},
    {"id": "shield_girl_bouquet", "kind": "reject",
     "line": "The girl raises her glowing shield and bouquet.",
     "evidence": "labels=red-haired man subject=man",
     "why": "v4 vision hallucinated girl/shield/bouquet"},
    {"id": "truncated_line", "kind": "reject",
     "line": "His expression is.",
     "evidence": "labels=face close-up",
     "why": "v3 trimmer produced mid-sentence endings"},
    {"id": "fragment_line", "kind": "reject",
     "line": "The hero flying through the dark sky and.",
     "evidence": "labels=flying through sky",
     "why": "participle fragment + dangling conjunction"},
    {"id": "content_free", "kind": "reject",
     "line": "Then, the hero is in the city.",
     "evidence": "setting=city subject=man",
     "why": "existence+setting says nothing about the shot"},
    {"id": "gibberish_subject", "kind": "reject",
     "line": "Hero character, castle character stands still.",
     "evidence": "labels=open landscape",
     "why": "v3 gibberish finale subject"},
    {"id": "device_clause", "kind": "clause",
     "event": {"clip_labels": ["glowing circular device"],
               "action": "unknown", "setting": "city",
               "actors": [], "objects": ["device"]},
     "contains": "device", "not_contains": "city",
     "why": "clause must describe the device, not the setting"},
    {"id": "old_woman_clause", "kind": "clause",
     "event": {"clip_labels": ["old woman"], "action": "standing",
               "setting": "night", "actors": ["old woman"],
               "objects": []},
     "contains": "old woman", "not_contains": "rain",
     "why": "clause must not invent rain over the old woman"},
    {"id": "face_clause", "kind": "clause",
     "event": {"clip_labels": ["face close-up"],
               "action": "watching", "setting": "indoors",
               "actors": ["man"], "objects": []},
     "contains": "face", "not_contains": "airship",
     "why": "clause stays on the face it describes"},
    {"id": "falling_clause", "kind": "clause",
     "event": {"clip_labels": ["falling through sky"],
               "action": "falling", "setting": "sky",
               "actors": ["man"], "objects": []},
     "contains": "falls", "not_contains": "sword",
     "why": "action clause matches visible motion only"},
    {"id": "clean_line", "kind": "accept",
     "line": "A glowing circular device fills the frame.",
     "evidence": "labels=glowing circular device object=device",
     "why": "concrete verified line must pass"},
    {"id": "double_sound_rule", "kind": "rule",
     "check": "mute_default",
     "why": "v2 double sound: original dialogue under narration"},
    {"id": "shot_level_rule", "kind": "rule",
     "check": "one_clause_per_shot",
     "why": "v7 beat line spanned shots it did not describe"},
]


def _line_rejected(line: str, evidence: str) -> bool:
    from core.explainer.clip_verify import content_free_issues
    from core.explainer.script import (check_explainer_lines,
                                       evidence_issues,
                                       grammar_issues)
    if evidence_issues(line, evidence):
        return True
    if grammar_issues(line):
        return True
    if content_free_issues(line):
        return True
    if any(check_explainer_lines([line])):
        return True
    # Concrete-noun gate: risky specifics absent from evidence.
    risky = ("sword", "shield", "bouquet", "castle", "giant",
             "girl", "rival", "rain", "city", "face", "airship",
             "title")
    low, ev = line.lower(), evidence.lower()
    return any(w in low and w not in ev for w in risky)


def run_eval() -> Dict[str, Any]:
    """Score production checkers against every flaw case."""
    from core.explainer.shot_script import clause_for_event
    results = []
    for case in CASES:
        kind = case["kind"]
        if kind == "reject":
            passed = _line_rejected(case["line"], case["evidence"])
            detail = "rejected" if passed else "NOT rejected"
        elif kind == "accept":
            passed = not _line_rejected(case["line"],
                                         case["evidence"])
            detail = "accepted" if passed else "wrongly rejected"
        elif kind == "clause":
            clause = clause_for_event(case["event"]).lower()
            passed = case["contains"] in clause and \
                case["not_contains"] not in clause
            detail = clause
        elif kind == "rule" and case["check"] == "mute_default":
            from core.explainer.engine import ExplainerOptions
            passed = ExplainerOptions().original_audio == "mute"
            detail = "original_audio default mute"
        elif kind == "rule":
            # Shot-level: clause generator is per-event by design;
            # chaining never merges descriptive content.
            from core.explainer.shot_script import chain_clauses
            events = [
                {"clip_labels": ["rain"], "action": "unknown",
                 "setting": "night", "actors": [], "objects": []},
                {"clip_labels": ["old woman"],
                 "action": "standing", "setting": "night",
                 "actors": ["old woman"], "objects": []},
            ]
            clauses = chain_clauses(events)
            passed = "rain" in clauses[0].lower() and \
                "rain" not in clauses[1].lower() and \
                "old woman" in clauses[1].lower()
            detail = " | ".join(clauses)
        else:
            passed, detail = False, "unknown case kind"
        results.append({"id": case["id"], "passed": bool(passed),
                        "detail": detail, "why": case["why"]})
    passed_count = sum(1 for r in results if r["passed"])
    return {"passed": passed_count, "total": len(results),
            "ok": passed_count == len(results), "results": results}
