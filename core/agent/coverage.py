"""Coverage, story blueprint and rhythm planning for the recap agent."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

SECTION_ORDER = ("hook", "setup", "rising", "climax", "resolution")
SECTION_SHARE = {
    "hook": 0.08, "setup": 0.17, "rising": 0.30,
    "climax": 0.25, "resolution": 0.20,
}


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
                hook_score=hook))
    else:
        for index, clip in enumerate(clips):
            beats.append(Beat(
                beat_id=f"b{index + 1}", start=clip.start,
                end=clip.end,
                text=clip.name or clip.source_path.rsplit("\\", 1)[-1],
                clip_id=clip.id))
    return {
        "beats": [beat.as_dict() for beat in beats],
        "characters": sorted({name for beat in beats
                              for name in beat.characters}),
        "visual_clips": len(clips),
    }


def build_blueprint(coverage: Dict[str, Any], style: Dict[str, Any],
                    target_duration: float | None = None) -> Dict[str, Any]:
    beats = list(coverage.get("beats", []))
    if not beats:
        return {"sections": [], "beats": []}
    target = float(target_duration or style.get("target_duration")
                   or max(beat["end"] for beat in beats))
    count = len(beats)
    if count >= 5:
        groups = [
            ("hook", beats[:1]),
            ("setup", beats[1:max(2, int(count * 0.25))]),
            ("rising", beats[max(2, int(count * 0.25)):
                             max(3, int(count * 0.6))]),
            ("climax", beats[max(3, int(count * 0.6)):
                             max(4, int(count * 0.85))]),
            ("resolution", beats[max(4, int(count * 0.85)):]),
        ]
    else:
        groups = [("hook", beats[:1]), ("setup", beats[1:]),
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
        "sections": sections,
        "beats": beats,
    }


def build_rhythm(style: Dict[str, Any], blueprint: Dict[str, Any]) -> Dict[str, Any]:
    pacing = str(style.get("pacing", "balanced"))
    bpm = max(40.0, float(style.get("bpm", 120) or 120))
    interval = {"fast": 1.6, "balanced": 2.6, "slow": 4.0}.get(pacing, 2.6)
    return {
        "bpm": bpm,
        "beat_interval": round(60.0 / bpm, 3),
        "target_cut_interval": interval,
        "cut_policy": (
            "Cut on story beats and musical phrases, not on every beat. "
            "Hold reaction shots after emotional lines."),
        "music_ducking": True,
        "sections": [
            {"name": section["name"], "seconds": section["seconds"]}
            for section in blueprint.get("sections", [])
        ],
    }
