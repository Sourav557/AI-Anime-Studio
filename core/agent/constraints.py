"""Typed constraints for agent edits."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ConstraintLedger:
    target_duration: float | None = None
    duration_tolerance: float = 1.5
    max_cuts: int | None = None
    min_shot_duration: float = 0.4
    forbidden_terms: List[str] = field(default_factory=list)
    language: str = ""
    platform: str = ""
    require_rhythm_variation: bool = False
    min_cut_variation: float = 0.15

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "ConstraintLedger":
        data = data or {}
        target = data.get("target_duration")
        return cls(
            target_duration=float(target) if target is not None else None,
            duration_tolerance=float(data.get("duration_tolerance", 1.5)),
            max_cuts=(int(data["max_cuts"])
                      if data.get("max_cuts") is not None else None),
            min_shot_duration=float(data.get("min_shot_duration", 0.4)),
            forbidden_terms=[str(term).lower()
                             for term in data.get("forbidden_terms", [])],
            language=str(data.get("language", "")),
            platform=str(data.get("platform", "")),
            require_rhythm_variation=bool(
                data.get("require_rhythm_variation", False)),
            min_cut_variation=float(data.get("min_cut_variation", 0.15)),
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "target_duration": self.target_duration,
            "duration_tolerance": self.duration_tolerance,
            "max_cuts": self.max_cuts,
            "min_shot_duration": self.min_shot_duration,
            "forbidden_terms": self.forbidden_terms,
            "language": self.language,
            "platform": self.platform,
            "require_rhythm_variation": self.require_rhythm_variation,
            "min_cut_variation": self.min_cut_variation,
        }

    def verify(self, timeline) -> List[Dict[str, str]]:
        issues: List[Dict[str, str]] = []
        duration = float(timeline.duration)
        if self.target_duration is not None:
            delta = abs(duration - self.target_duration)
            if delta > self.duration_tolerance:
                issues.append({
                    "severity": "error",
                    "code": "duration",
                    "message": (
                        f"Duration is {duration:.2f}s; target is "
                        f"{self.target_duration:.2f}s "
                        f"(tolerance {self.duration_tolerance:.2f}s)."),
                })
        visual = [clip for clip in timeline.clips
                  if clip.role == "video" and clip.track == 0]
        if self.require_rhythm_variation and len(visual) >= 3:
            starts = sorted(clip.start for clip in visual)
            intervals = [b - a for a, b in zip(starts, starts[1:])]
            if max(intervals) - min(intervals) < self.min_cut_variation:
                issues.append({
                    "severity": "error",
                    "code": "fixed_rhythm",
                    "message": (
                        "Cut intervals are too uniform; vary the rhythm "
                        "instead of cutting every fixed interval."),
                })
        if self.max_cuts is not None and len(visual) - 1 > self.max_cuts:
            issues.append({
                "severity": "error",
                "code": "max_cuts",
                "message": (f"{len(visual) - 1} cuts exceed the limit of "
                            f"{self.max_cuts}."),
            })
        short = [clip for clip in visual
                 if clip.duration + 0.001 < self.min_shot_duration]
        if short:
            issues.append({
                "severity": "error",
                "code": "min_shot",
                "message": (f"{len(short)} shot(s) are shorter than "
                            f"{self.min_shot_duration:.2f}s."),
            })
        blocked = [clip for clip in timeline.clips
                   if getattr(clip, "source_path", "")
                   and not os.path.exists(clip.source_path)]
        if blocked:
            issues.append({
                "severity": "error",
                "code": "missing_media",
                "message": f"{len(blocked)} clip source(s) are missing.",
            })
        if self.forbidden_terms:
            text = " ".join(
                f"{clip.text} {clip.name}" for clip in timeline.clips).lower()
            found = [term for term in self.forbidden_terms if term in text]
            if found:
                issues.append({
                    "severity": "error",
                    "code": "forbidden_terms",
                    "message": "Forbidden content remains: " + ", ".join(found),
                })
        return issues
