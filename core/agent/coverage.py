"""Coverage, story blueprint and rhythm planning for the recap agent."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

SECTION_ORDER = ("hook", "setup", "rising", "climax", "resolution")
SECTION_SHARE = {
    "hook": 0.08, "setup": 0.17, "rising": 0.30,
    "climax": 0.25, "resolution": 0.20,
}
INTRO_WORDS = (
    "intro", "opening", "logo", "channel", "subscribe", "watermark",
    "episode title", "title card", "branding",
)


def _kind_for(text: str, name: str = "") -> str:
    haystack = f"{name} {text}".lower()
    return "intro" if any(word in haystack for word in INTRO_WORDS) else "scene"


@dataclass
class Beat:
    beat_id: str
    start: float
    end: float
    text: str
    characters: List[str] = field(default_factory=list)
    kind: str = "scene"
    clip_id: int | None = None
    hook_score: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "beat_id": self.beat_id,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "characters": list(self.characters),
            "kind": self.kind,
            "clip_id": self.clip_id,
            "hook_score": self.hook_score,
        }


def build_coverage(project, timeline) -> Dict[str, Any]:
    """Map story segments and timeline clips to a coverage list."""
    clips = [clip for clip in timeline.clips
             if clip.role == "video" and clip.track == 0]
    segments = list(getattr(project, "segments", []) or [])
    beats: List[Beat] = []
    if segments and clips:
        for index, clip in enumerate(clips):
            segment = getattr(clip, "original_segment", None)
            if segment is None and index < len(segments):
                segment = segments[index]
            text = ""
            characters: List[str] = []
            hook = 0.0
            if segment is not None:
                text = (segment.analysis or segment.narration
                        or " ".join(d.text for d in segment.dialogue))
                characters = list(segment.characters or [])
                hook = float(segment.hook_score or 0.0)
            beats.append(Beat(
                beat_id=f"b{index + 1}", start=clip.start,
                end=clip.end, text=text[:220],
                characters=characters, clip_id=clip.id,
                hook_score=hook, kind=_kind_for(text, clip.name)))
    else:
        for index, clip in enumerate(clips):
            name = clip.name or clip.source_path.rsplit("\\", 1)[-1]
            beats.append(Beat(
                beat_id=f"b{index + 1}", start=clip.start,
                end=clip.end, text=name, clip_id=clip.id,
                kind=_kind_for(name, clip.name)))
    return {
        "beats": [beat.as_dict() for beat in beats],
        "characters": sorted({name for beat in beats
                              for name in beat.characters}),
        "visual_clips": len(clips),
    }


HOOK_WORDS = (
    "kill", "die", "death", "betray", "secret", "reveal", "attack",
    "trap", "revenge", "truth", "missing", "disappear", "shock",
    "impossible", "final", "confess", "destroy",
)


def rank_hook(beats: List[Dict[str, Any]]) -> tuple[Dict[str, Any], str]:
    if not beats:
        return {}, ""
    candidates = [beat for beat in beats if beat.get("kind") != "intro"]
    if not candidates:
        candidates = list(beats)
    scored = []
    for beat in beats:
        text = str(beat.get("text", "")).lower()
        reasons = []
        score = float(beat.get("hook_score") or 0.0) * 10.0
        if score:
            reasons.append("hook_score")
        matched = [word for word in HOOK_WORDS if word in text]
        if matched:
            score += min(3, len(matched))
            reasons.extend(matched[:3])
        if "!" in text:
            score += 0.7
            reasons.append("exclamation")
        if "?" in text:
            score += 0.5
            reasons.append("question")
        if len(text) < 25:
            score += 0.2
        scored.append((score, beat, reasons))
    scored.sort(key=lambda item: item[0], reverse=True)
    _, beat, reasons = scored[0]
    return beat, ", ".join(reasons) or "first available beat"


def build_blueprint(coverage: Dict[str, Any], style: Dict[str, Any],
                    target_duration: float | None = None) -> Dict[str, Any]:
    beats = list(coverage.get("beats", []))
    if not beats:
        return {"sections": [], "beats": []}
    target = float(target_duration or style.get("target_duration")
                   or max(beat["end"] for beat in beats))
    hook_beat, hook_reason = rank_hook(beats)
    rest = [beat for beat in beats if beat is not hook_beat]
    ordered = [hook_beat] + rest
    count = len(ordered)
    if count >= 5:
        groups = [
            ("hook", ordered[:1]),
            ("setup", ordered[1:max(2, int(count * 0.25))]),
            ("rising", ordered[max(2, int(count * 0.25)):
                               max(3, int(count * 0.6))]),
            ("climax", ordered[max(3, int(count * 0.6)):
                               max(4, int(count * 0.85))]),
            ("resolution", ordered[max(4, int(count * 0.85)):]),
        ]
    else:
        groups = [("hook", ordered[:1]), ("setup", ordered[1:]),
                  ("rising", []), ("climax", []), ("resolution", [])]
    sections = []
    for name, group in groups:
        if not group and name not in ("hook", "setup"):
            continue
        sections.append({
            "name": name,
            "share": SECTION_SHARE[name],
            "seconds": round(target * SECTION_SHARE[name], 2),
            "beat_ids": [beat["beat_id"] for beat in group],
            "purpose": {
                "hook": "stop the scroll and establish stakes",
                "setup": "who, where and why",
                "rising": "escalate conflict and reveal information",
                "climax": "payoff the strongest beat",
                "resolution": "land the outcome and next-episode pull",
            }[name],
        })
    return {
        "target_duration": round(target, 2),
        "hook": {
            "beat_id": hook_beat.get("beat_id"),
            "reason": hook_reason,
            "text": hook_beat.get("text", ""),
        },
        "sections": sections,
        "beats": ordered,
    }


def build_rhythm(style: Dict[str, Any], blueprint: Dict[str, Any],
                 audio: Dict[str, Any] | None = None) -> Dict[str, Any]:
    pacing = str(style.get("pacing", "balanced"))
    audio = audio or {}
    detected = audio.get("bpm")
    bpm = max(40.0, float(detected or style.get("bpm", 120) or 120))
    interval = {"fast": 1.6, "balanced": 2.6, "slow": 4.0}.get(pacing, 2.6)
    if detected:
        # Keep the style target, but align it to a musical subdivision.
        beat = 60.0 / bpm
        interval = max(0.8, min(6.0, round(interval / beat) * beat))
    return {
        "bpm": bpm,
        "bpm_source": "audio" if detected else "style",
        "bpm_confidence": float(audio.get("confidence", 0.0)),
        "beat_interval": round(60.0 / bpm, 3),
        "target_cut_interval": round(interval, 3),
        "beat_times": list(audio.get("beat_times", []))[:120],
        "audio_source": audio.get("source", ""),
        "cut_policy": (
            "Cut on story beats and musical phrases, not on every beat. "
            "Hold reaction shots after emotional lines."),
        "music_ducking": True,
        "sections": [
            {"name": section["name"], "seconds": section["seconds"]}
            for section in blueprint.get("sections", [])
        ],
    }
