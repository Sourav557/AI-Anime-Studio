"""Retention audit for the first 30 seconds of a recap."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from core.editor.model import Timeline
from core.project import Project


@dataclass
class RetentionReport:
    score: float
    issues: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self):
        return {
            "score": self.score, "issues": self.issues,
            "metrics": self.metrics,
        }


def audit_retention(project: Project, timeline: Timeline) -> RetentionReport:
    issues = []
    duration = max(1.0, timeline.duration)
    video = sorted(
        (clip for clip in timeline.clips if clip.role == "video"),
        key=lambda clip: clip.start)
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    words = sum(len((seg.narration or "").split())
                for seg in project.segments)
    wpm = words / duration * 60

    first_start = video[0].start if video else duration
    shots_30 = sum(1 for clip in video if clip.start < 30)
    first_narration = min(
        (seg.visual.start for seg in project.segments
         if (seg.narration or "").strip()), default=duration)
    hook_words = len((project.segments[0].narration or "").split()) \
        if project.segments else 0

    score = 10.0
    if first_start > 0.5:
        score -= 2
        issues.append("Opens with dead air or a gap.")
    if first_narration > 3.0:
        score -= 2
        issues.append("First narration arrives after 3 seconds.")
    if shots_30 < 5:
        score -= 1.5
        issues.append("Fewer than five visual beats in the first 30 seconds.")
    if not 5 <= hook_words <= 18:
        score -= 1
        issues.append("Hook line is outside 5-18 spoken words.")
    if wpm < 120 or wpm > 190:
        score -= 1
        issues.append(f"Narration pace is {wpm:.0f} wpm; target 120-190.")
    if not captions:
        score -= 1
        issues.append("No captions in the timeline.")
    if not any("you" in (seg.narration or "").lower()
               for seg in project.segments[:3]):
        score -= 0.5
        issues.append("No watch-contract or direct address in the opening.")

    metrics = {
        "duration": round(duration, 2),
        "first_video_start": round(first_start, 2),
        "first_narration_start": round(first_narration, 2),
        "video_beats_first_30s": shots_30,
        "hook_words": hook_words,
        "words": words,
        "wpm": round(wpm, 1),
        "captions": len(captions),
    }
    return RetentionReport(round(max(0.0, score), 1), issues, metrics)
