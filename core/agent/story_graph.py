"""Story structure from narration plus local visual evidence.

This is not a vision-language model. It builds an inspectable beat graph from
the script and the frame signals we can actually measure.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List

HOOK = ("suddenly", "wake", "door", "blood", "kill", "why", "what", "stop",
        "run", "help", "scream", "start")
CONFLICT = ("fight", "attack", "enemy", "hate", "angry", "damn", "no", "never",
            "threat", "betray", "break", "punch", "weapon")
PAYOFF = ("finally", "truth", "reveal", "win", "die", "end", "promise",
          "together", "home", "understand", "sorry", "thank")


@dataclass
class StoryBeat:
    segment_id: int
    start: float
    end: float
    role: str
    importance: float
    narration: str
    face_ratio: float
    visual_interest: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _score(text: str) -> tuple:
    lower = text.lower()
    hook = sum(1 for word in HOOK if word in lower)
    conflict = sum(1 for word in CONFLICT if word in lower)
    payoff = sum(1 for word in PAYOFF if word in lower)
    best = max(hook, conflict, payoff)
    role = ("hook" if hook == best and hook else
            "conflict" if conflict == best and conflict else
            "payoff" if payoff == best and payoff else "beat")
    return role, float(best)


def build_story_graph(project, timeline, visual: Dict[str, Any] | None = None
                      ) -> Dict[str, Any]:
    visual_by_clip = {}
    for item in (visual or {}).get("frames", []):
        try:
            visual_by_clip[int(item.get("clip_id"))] = item
        except (TypeError, ValueError):
            continue
    beats: List[StoryBeat] = []
    for segment in (getattr(project, "segments", []) or [])[:80]:
        text = str(getattr(segment, "narration", "") or "").strip()
        if not text:
            text = " ".join(
                str(getattr(dialogue, "text", "") or "")
                for dialogue in (getattr(segment, "dialogue", []) or []))
        role, keyword = _score(text)
        clip_id = None
        segment_id = getattr(segment, "id", None)
        clip = next((item for item in timeline.clips
                     if getattr(getattr(item, "original_segment", None),
                                "id", None) == segment_id
                     and getattr(item, "role", "") == "video"), None)
        if clip is not None:
            clip_id = clip.id
            start = float(getattr(clip, "start", 0.0) or 0.0)
            end = float(getattr(clip, "end", start + 2.0) or start + 2.0)
        else:
            visual_obj = getattr(segment, "visual", None)
            start = float(getattr(visual_obj, "start", 0.0) or 0.0)
            end = float(getattr(visual_obj, "end", start + 2.0) or start + 2.0)
        visual_data = visual_by_clip.get(clip_id, {})
        face = float(visual_data.get("face_ratio", 0.0) or 0.0)
        interest = float(visual_data.get("visual_interest", 0.0) or 0.0)
        importance = min(1.0, keyword * 0.25 + face * 1.5 + interest * 0.4)
        if role in ("hook", "payoff"):
            importance = min(1.0, importance + 0.15)
        beats.append(StoryBeat(
            segment_id=int(getattr(segment, "id", 0) or 0),
            start=round(start, 3), end=round(max(start + 0.1, end), 3),
            role=role, importance=round(importance, 3), narration=text[:300],
            face_ratio=round(face, 4), visual_interest=round(interest, 3)))
    total = len(beats)
    sections = {
        "setup": [beat.as_dict() for beat in beats[:max(1, total // 5)]],
        "rising": [beat.as_dict() for beat in beats[max(1, total // 5):
                                                     max(2, total * 3 // 5)]],
        "climax": [beat.as_dict() for beat in beats[max(2, total * 3 // 5):]],
    }
    return {
        "beats": [beat.as_dict() for beat in beats],
        "sections": sections,
        "hook": next((beat.as_dict() for beat in beats
                      if beat.role == "hook"), None),
        "payoff": next((beat.as_dict() for beat in reversed(beats)
                        if beat.role == "payoff"), None),
        "protected_ids": [beat.segment_id for beat in beats
                          if beat.importance >= 0.45],
    }


def top_beats(graph: Dict[str, Any], limit: int = 3) -> List[Dict[str, Any]]:
    return sorted(
        (beat for beat in graph.get("beats", []) if beat.get("narration")),
        key=lambda beat: -float(beat.get("importance", 0.0)))[:limit]
