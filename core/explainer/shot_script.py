"""Shot-level narration (Explainer v8).

Diagnosis of v7: a BEAT line played over 3-4 shots, and the engine
kept at least two shots per beat even when CLIP said the line did
not match them. So "one face in close-up" played over falling /
airship frames and "rain in the dark" played over the old woman.
Beat-level abstraction IS the flaw: a line cannot describe shots
it was not written from.

v8 unit of narration = ONE SHOT. Every shot gets its own clause
(6-10 words, 2-3.5 s) generated only from that shot's consensus
facts + CLIP labels, CLIP-verified against that shot's own
start/mid/end frames. A failing shot is replaced from the spare
pool or dropped -- never narrated around, never kept to fill a
beat. Clauses chain with causal connectors only when adjacent
events share a subject/object; otherwise the clause stands alone,
so no sentence ever spans a shot it does not describe.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.explainer.events import SETTING_PHRASE, _subject_phrase

# Concrete clause per CLIP rich label: describes exactly what the
# label means, nothing more. 6-10 words each.
LABEL_CLAUSE = {
    "glowing circular device": "A glowing circular device fills the frame",
    "face close-up": "The camera holds on one face",
    "red-haired man": "The red-haired hero fills the frame",
    "old woman": "An old woman with white hair appears",
    "airplane": "A plane cuts across the sky",
    "crowd watching": "A crowd watches in complete silence",
    "rain": "Rain falls through the dark",
    "lightning": "Lightning tears across the stormy sky",
    "bridge at sunset": "The bridge stretches into the sunset",
    "city rooftops": "The city rooftops spread out below",
    "open landscape": "The wide landscape opens up ahead",
    "falling through sky": "The hero falls through the sky",
    "flying through sky": "The hero flies through the sky",
    "holding glowing object": "Hands hold a glowing object close",
    "large machine": "A towering machine dominates the frame",
    "empty scenery": "Empty scenery stretches to the horizon",
    "night sky": "The dark night sky fills the frame",
    "two people together": "Two figures stand together in frame",
    "person walking alone": "One figure walks alone through frame",
    "storm clouds": "Storm clouds gather overhead in darkness",
}
ACTION_CLAUSE = {
    "falling": "The hero falls through the air",
    "flying": "The hero flies through the air",
    "running": "The hero runs with urgent speed",
    "walking": "The hero walks forward alone",
    "holding": "The hero holds on tight",
    "reaching": "The hero reaches out slowly",
    "watching": "The hero watches without moving",
    "standing": "The hero stands completely still",
    "turning": "The hero turns toward camera",
    "pointing": "The hero points toward the sky",
    "climbing": "The hero climbs steadily upward",
    "fighting": "The hero fights with full force",
    "talking": "The hero speaks to someone unseen",
    "sitting": "The hero sits in silence",
}
# Connectors allowed only between graph-linked adjacent events.
CONNECTORS = ("Then, ", "But then, ", "Meanwhile, ", "After that, ")


LABEL_CLAUSE_ALT = {
    "glowing circular device": "The glowing device pulses with light",
    "face close-up": "One face fills the whole frame",
    "red-haired man": "The red-haired hero stares ahead",
    "old woman": "The old woman waits in silence",
    "two people together": "Two figures share the frame",
    "rain": "Rain streaks through the darkness",
    "falling through sky": "The hero drops through open sky",
    "flying through sky": "The hero soars through open sky",
}
SHORT_CLAUSE = {
    "two people together": "Two figures stand together",
    "city rooftops": "City rooftops spread below",
    "glowing circular device": "A glowing device fills frame",
    "red-haired man": "The red-haired hero appears",
    "face close-up": "One face fills frame",
    "old woman": "An old woman appears",
    "rain": "Rain falls in darkness",
}


def clause_for_event(event: Dict[str, Any],
                     identity: str = "The hero",
                     variant: int = 0) -> str:
    """One clause describing ONLY this shot's verified facts."""
    span = float(event.get("shot_end", event.get("end", 0))) - \
        float(event.get("shot_start", event.get("start", 0)))
    short = 0 < span < 2.2
    clause = ""
    for label in event.get("clip_labels", []):
        if short and label in SHORT_CLAUSE:
            clause = SHORT_CLAUSE[label]
            break
        if variant and label in LABEL_CLAUSE_ALT:
            clause = LABEL_CLAUSE_ALT[label]
            break
        if label in LABEL_CLAUSE:
            clause = LABEL_CLAUSE[label]
            break
    if not clause:
        clause = ACTION_CLAUSE.get(event.get("action", ""), "")
    if not clause:
        subject = _subject_phrase(event)
        if subject:
            clause = subject[:1].upper() + subject[1:] + \
                " fills the frame"
    if not clause and event.get("dialogue"):
        clause = f"{identity} listens as words land"
    if not clause:
        clause = f"{identity} moves through the scene"
    setting = SETTING_PHRASE.get(event.get("setting", ""), "")
    words = clause.split()
    if setting and len(words) < 7 and \
            setting.split()[-1] not in clause.lower():
        clause = f"{clause} {setting}"
    return clause.strip().rstrip(".") + "."


def _shares_subject(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    shared = (set(a.get("actors", [])) & set(b.get("actors", []))) | \
             (set(a.get("objects", [])) & set(b.get("objects", []))) | \
             (set(a.get("clip_labels", []))
              & set(b.get("clip_labels", [])))
    shared.discard("unknown")
    return bool(shared)


def chain_clauses(events: Sequence[Dict[str, Any]],
                  identity: str = "The hero",
                  question: str = "") -> List[str]:
    """Per-shot clauses, connector only for linked neighbours.

    Hook clause carries the central question (a question claims
    nothing about the picture); final clause carries the
    cliffhanger question. Descriptive content stays shot-local.
    """
    clauses: List[str] = []
    seen: Dict[str, int] = {}
    for i, event in enumerate(events):
        base = clause_for_event(event, identity)
        variant = seen.get(base, 0)
        seen[base] = variant + 1
        clause = clause_for_event(event, identity,
                                  variant=variant) if variant else base
        span = float(event.get("shot_end", event.get("end", 0))) - \
            float(event.get("shot_start", event.get("start", 0)))
        short = 0 < span < 2.2
        if i > 0 and not short and \
                _shares_subject(events[i - 1], event):
            connector = CONNECTORS[i % len(CONNECTORS)]
            clause = connector + clause[:1].lower() + clause[1:]
        if i == 0 and question:
            clause = clause + " " + question
        if i == len(events) - 1 and len(events) > 1:
            clause = clause + " What happens next?"
        clauses.append(re.sub(r"\s+", " ", clause).strip())
    return clauses


def coverage_report(events: Sequence[Dict[str, Any]],
                    source_duration: float) -> Dict[str, Any]:
    """Story-spine coverage: beginning / climax / ending shown."""
    if not events or source_duration <= 0:
        return {"ok": False, "warnings": ["no events selected"]}
    fracs = [e["start"] / source_duration for e in events]
    climax = max(events, key=lambda e: (e.get("importance", 0),
                                        e["start"]))
    report = {
        "first_frac": round(min(fracs), 3),
        "last_frac": round(max(fracs), 3),
        "climax_frac": round(climax["start"] / source_duration, 3),
        "shots": len(events),
        "warnings": [],
    }
    if report["first_frac"] > 0.15:
        report["warnings"].append(
            f"first shot at {report['first_frac']:.0%} of film "
            "(>15%): beginning not shown")
    if report["climax_frac"] < 0.70:
        report["warnings"].append(
            f"climax shot at {report['climax_frac']:.0%} of film "
            "(<70%): climax may be missing")
    if report["last_frac"] < 0.85:
        report["warnings"].append(
            f"last shot at {report['last_frac']:.0%} of film "
            "(<85%): ending not shown")
    report["ok"] = not report["warnings"]
    return report


def _event_rank(event: Dict[str, Any]) -> float:
    clip = event.get("clip") or {}
    return (float(event.get("confidence", 0)) * 1.5
            + float(event.get("importance", 0))
            + float(clip.get("score", 0) or 0))


def select_spine(events: Sequence[Dict[str, Any]],
                 target_seconds: float,
                 source_duration: float,
                 ) -> Tuple[List[Dict[str, Any]],
                            List[Dict[str, Any]]]:
    """Verified shots in source order covering the whole story.

    Windows across the film, best verified shot per window, then
    force beginning (<15%), climax (>70%) and ending (>85%) slots
    when verified candidates exist there. Returns (selected,
    spares) -- spares replace shots that fail clause verification.
    """
    verified = [e for e in events if e.get("verified")]
    if not verified:
        return [], []
    want = max(10, min(24, round(target_seconds / 2.8)))
    want = min(want, len(verified))
    duration = source_duration or verified[-1]["end"]
    selected: List[Dict[str, Any]] = []
    used = set()
    for i in range(want):
        lo, hi = duration * i / want, duration * (i + 1) / want
        window = [e for e in verified if e["id"] not in used
                  and lo <= (e["start"] + e["end"]) / 2 < hi]
        if not window:
            continue
        best = max(window, key=_event_rank)
        selected.append(best)
        used.add(best["id"])
    # Coverage anchors: beginning, climax, ending.
    anchors = [
        min(verified, key=lambda e: e["start"]),
        max((e for e in verified
             if e["start"] >= duration * 0.70),
            key=lambda e: e.get("importance", 0), default=None),
        max(verified, key=lambda e: e["start"]),
    ]
    for anchor in anchors:
        if anchor is not None and anchor["id"] not in used:
            selected.append(anchor)
            used.add(anchor["id"])
    # Fill to target with best remaining verified shots spaced
    # from those already chosen (windows can be empty where
    # verification discarded everything; clustered verified
    # shots still tell the story in order).
    if len(selected) < want:
        rest = sorted((e for e in verified if e["id"] not in used),
                      key=lambda e: -_event_rank(e))
        for event in rest:
            if len(selected) >= want:
                break
            if all(abs(event["start"] - s["start"]) >= 3.0
                   for s in selected):
                selected.append(event)
                used.add(event["id"])
    selected.sort(key=lambda e: e["start"])
    # De-duplicate near-identical adjacent shots (same label+action
    # within 4 s) -- repetition is a flaw, keep the stronger one,
    # unless that would drop below 10 shots.
    deduped: List[Dict[str, Any]] = []
    for event in selected:
        prev = deduped[-1] if deduped else None
        if prev and len(selected) > 10 \
                and event["start"] - prev["start"] < 4.0 \
                and clause_for_event(event) == clause_for_event(prev):
            if _event_rank(event) > _event_rank(prev):
                deduped[-1] = event
            continue
        deduped.append(event)
    selected = deduped
    spares = sorted((e for e in verified
                     if e["id"] not in {s["id"] for s in selected}),
                    key=lambda e: -_event_rank(e))
    return selected, spares


def role_for_position(index: int, total: int) -> str:
    if index == 0:
        return "hook"
    if index == total - 1:
        return "cliffhanger"
    frac = index / max(1, total - 1)
    if frac < 0.3:
        return "promise"
    if frac < 0.55:
        return "escalation"
    if frac < 0.8:
        return "reversal"
    return "climax"
