"""Technical acceptance and delivery gating for professional Auto Edit.

This module does not pretend to measure taste. It measures the hard failures
that make an edit unusable: gaps, caption collisions, missing audio, missing
picture, absent finishing, and QC failure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TechnicalReport:
    duration: float = 0.0
    video_clips: int = 0
    dialogue_clips: int = 0
    caption_clips: int = 0
    video_gap_seconds: float = 0.0
    dialogue_gap_seconds: float = 0.0
    caption_overlaps: int = 0
    broll_clips: int = 0
    music_beds: int = 0
    sfx_clips: int = 0
    motion_clips: int = 0
    graded_clips: int = 0
    issues: List[Dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "duration": round(self.duration, 3),
            "video_clips": self.video_clips,
            "dialogue_clips": self.dialogue_clips,
            "caption_clips": self.caption_clips,
            "video_gap_seconds": round(self.video_gap_seconds, 3),
            "dialogue_gap_seconds": round(self.dialogue_gap_seconds, 3),
            "caption_overlaps": self.caption_overlaps,
            "broll_clips": self.broll_clips,
            "music_beds": self.music_beds,
            "sfx_clips": self.sfx_clips,
            "motion_clips": self.motion_clips,
            "graded_clips": self.graded_clips,
            "issues": list(self.issues),
        }


def _gaps(clips) -> float:
    ordered = sorted(clips, key=lambda clip: (clip.start, clip.id))
    total = 0.0
    for previous, current in zip(ordered, ordered[1:]):
        gap = float(current.start) - float(previous.end)
        if gap > 0.05:
            total += gap
    return total


def technical_report(timeline, qc=None) -> TechnicalReport:
    clips = list(getattr(timeline, "clips", []) or [])
    videos = [clip for clip in clips
              if clip.role == "video" and getattr(clip, "track", 0) == 0]
    dialogue = [clip for clip in clips
                if clip.role == "audio"
                and clip.audio_bus in ("dialogue", "voice")]
    captions = [clip for clip in clips if clip.role == "caption"]
    report = TechnicalReport(
        duration=float(getattr(timeline, "duration", 0.0) or 0.0),
        video_clips=len(videos),
        dialogue_clips=len(dialogue),
        caption_clips=len(captions),
        video_gap_seconds=_gaps(videos),
        dialogue_gap_seconds=_gaps(dialogue),
        broll_clips=sum(1 for clip in clips if clip.name == "B-roll"),
        music_beds=sum(1 for clip in clips
                       if clip.role == "audio" and clip.audio_bus == "music"),
        sfx_clips=sum(1 for clip in clips
                      if clip.role == "audio" and clip.audio_bus == "effects"),
        motion_clips=sum(1 for clip in videos
                         if clip.scale_keyframes or clip.position_keyframes),
        graded_clips=sum(1 for clip in videos
                         if clip.effects.get("contrast")
                         or clip.effects.get("saturation")),
    )
    if not videos:
        report.issues.append({"severity": "error", "code": "no_picture",
                              "message": "Timeline has no video."})
    if report.video_gap_seconds > 0.05:
        report.issues.append({"severity": "error", "code": "video_gap",
                              "message": "Picture gap exceeds 50ms."})
    if report.dialogue_gap_seconds > 0.05:
        report.issues.append({"severity": "error", "code": "audio_gap",
                              "message": "Dialogue gap exceeds 50ms."})
    if report.caption_clips == 0:
        report.issues.append({"severity": "warning", "code": "no_captions",
                              "message": "No captions were generated."})
    ordered = sorted(captions, key=lambda clip: (clip.start, clip.id))
    overlaps = sum(1 for previous, current in zip(ordered, ordered[1:])
                   if current.start < previous.end - 0.001)
    report.caption_overlaps = overlaps
    if overlaps:
        report.issues.append({"severity": "error", "code": "caption_overlap",
                              "message": f"{overlaps} caption overlap(s)."})
    if qc is not None and not bool(getattr(qc, "ok", False)):
        report.issues.append({"severity": "error", "code": "qc_failed",
                              "message": "Export QC failed."})
    return report


def acceptance(report: TechnicalReport) -> Dict[str, Any]:
    """Hard technical acceptance, not an audience rating."""
    checks = {
        "picture": report.video_clips > 0,
        "video_continuity": report.video_gap_seconds <= 0.05,
        "dialogue_continuity": report.dialogue_gap_seconds <= 0.05,
        "caption_collision": report.caption_overlaps == 0,
        "captions": report.caption_clips > 0,
    }
    errors = [issue for issue in report.issues
              if issue.get("severity") == "error"]
    return {
        "passed": all(checks.values()) and not errors,
        "checks": checks,
        "errors": errors,
        "report": report.as_dict(),
    }


@dataclass
class DeliveryDecision:
    allowed: bool
    confidence: float
    reasons: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"allowed": self.allowed, "confidence": self.confidence,
                "reasons": self.reasons}


def delivery_gate(report: TechnicalReport, qc=None,
                  agent_confidence: Optional[float] = None,
                  settings: Optional[Dict[str, Any]] = None) -> DeliveryDecision:
    """L4 delivery is opt-in and only after hard technical acceptance.

    Default is supervised delivery. This gate never enables unattended delivery
    on its own.
    """
    settings = settings or {}
    reasons = []
    tech = acceptance(report)
    if not tech["passed"]:
        reasons.append("technical acceptance failed")
    if qc is not None and not bool(getattr(qc, "ok", False)):
        reasons.append("export QC failed")
    if agent_confidence is not None and agent_confidence < 0.75:
        reasons.append(f"agent confidence {agent_confidence:.2f} < 0.75")
    if not bool(settings.get("allow_l4_delivery", False)):
        reasons.append("L4 delivery is disabled in settings")
    allowed = not reasons
    confidence = 1.0
    confidence -= 0.35 * (not tech["passed"])
    if qc is not None:
        confidence -= 0.35 * (not bool(getattr(qc, "ok", False)))
    if agent_confidence is not None:
        confidence *= max(0.0, min(1.0, agent_confidence))
    return DeliveryDecision(allowed=allowed,
                            confidence=round(max(0.0, confidence), 3),
                            reasons=reasons)
