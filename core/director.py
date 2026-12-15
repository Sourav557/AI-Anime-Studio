"""Director Pass: choose the opening hook and configure delivery quality."""
from __future__ import annotations

from typing import Any, Dict, List

HOOK_WORDS = {
    "secret", "betray", "betrayal", "kill", "killed", "dead", "death",
    "hidden", "truth", "lie", "lies", "traitor", "revenge", "destroy",
    "burn", "war", "king", "queen", "power", "shocking", "exposed",
    "panic", "chaos", "demand", "threat", "treason",
}


def _score(segment, index: int) -> tuple[float, List[str]]:
    text = " ".join([
        str(getattr(segment, "narration", "") or ""),
        str(getattr(segment, "analysis", "") or ""),
        " ".join(
            str(getattr(item, "text", "") or "")
            for item in (getattr(segment, "dialogue", []) or [])),
    ]).lower()
    score = float(getattr(segment, "hook_score", 0.0) or 0.0)
    reasons = []
    if getattr(segment, "hook_score", None) is not None:
        reasons.append("coverage hook score")
    hits = sorted({word for word in HOOK_WORDS if word in text})
    if hits:
        score += min(3.0, 0.6 * len(hits))
        reasons.append("stakes: " + ", ".join(hits[:4]))
    if "?" in text:
        score += 0.5
        reasons.append("question")
    if "!" in text:
        score += 0.3
        reasons.append("exclamation")
    words = len(text.split())
    if 4 <= words <= 28:
        score += 0.4
        reasons.append("short setup")
    if index == 0:
        score += 0.2
        reasons.append("current opener")
    if any(word in text for word in (
            "intro", "opening", "logo", "subscribe", "channel")):
        score -= 10.0
        reasons.append("intro-like")
    return score, reasons


def hook_candidates(project, limit: int = 3) -> List[Dict[str, Any]]:
    candidates = []
    for index, segment in enumerate(getattr(project, "segments", [])):
        score, reasons = _score(segment, index)
        candidates.append({
            "segment_id": int(getattr(segment, "id", index + 1)),
            "score": round(score, 2),
            "reasons": reasons,
            "text": (getattr(segment, "narration", "")
                     or getattr(segment, "analysis", ""))[:160],
        })
    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates[:max(1, limit)]


def apply_director_pass(project) -> Dict[str, Any]:
    """Move the best hook segment first and record delivery defaults."""
    settings = project.settings
    settings.setdefault("normalize_loudness", True)
    settings.setdefault("auto_duck", True)
    if not settings.get("director_pass", False):
        report = {"applied": False, "reason": "director_pass disabled"}
        settings["director_report"] = report
        return report
    candidates = hook_candidates(project)
    if not candidates:
        report = {"applied": False, "reason": "no segments"}
        settings["director_report"] = report
        return report
    chosen = candidates[0]
    chosen_index = next(
        (index for index, segment in enumerate(project.segments)
         if int(getattr(segment, "id", -1)) == chosen["segment_id"]), None)
    if chosen_index is not None and chosen_index != 0:
        project.segments.insert(0, project.segments.pop(chosen_index))
    report = {
        "applied": True,
        "hook_segment_id": chosen["segment_id"],
        "hook_score": chosen["score"],
        "hook_reasons": chosen["reasons"],
        "candidates": candidates,
        "moved": bool(chosen_index not in (None, 0)),
        "normalize_loudness": bool(
            settings.get("normalize_loudness", True)),
    }
    settings["director_report"] = report
    return report
