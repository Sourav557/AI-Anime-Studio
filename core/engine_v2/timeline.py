"""Immutable timeline semantics with reversible edit commands."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Optional


@dataclass(frozen=True)
class ClipSpec:
    id: str
    track: int
    start: float
    duration: float
    source: str = ""
    in_point: float = 0.0
    role: str = "video"
    name: str = ""

    @property
    def end(self) -> float:
        return self.start + max(0.0, self.duration)


@dataclass(frozen=True)
class TimelineSpec:
    clips: tuple[ClipSpec, ...] = ()
    fps: float = 30.0

    def __post_init__(self):
        object.__setattr__(self, "clips", tuple(
            sorted(self.clips, key=lambda c: (c.track, c.start, c.id))))

    @property
    def duration(self) -> float:
        return max((clip.end for clip in self.clips), default=0.0)

    def find(self, clip_id: str) -> Optional[ClipSpec]:
        return next((clip for clip in self.clips if clip.id == clip_id), None)

    def range(self, start: float, end: float) -> tuple[ClipSpec, ...]:
        """Clips intersecting an exclusive time range."""
        return tuple(
            clip for clip in self.clips
            if clip.start < end and clip.end > start)

    def with_clips(self, clips: Iterable[ClipSpec]) -> "TimelineSpec":
        return replace(self, clips=tuple(clips))


def trim_clip(timeline: TimelineSpec, clip_id: str,
              in_point: float, duration: float) -> TimelineSpec:
    clip = timeline.find(clip_id)
    if clip is None:
        raise KeyError(f"unknown clip: {clip_id}")
    if duration <= 0:
        raise ValueError("duration must be positive")
    updated = replace(clip, in_point=max(0.0, float(in_point)),
                      duration=float(duration))
    return timeline.with_clips(
        updated if item.id == clip_id else item for item in timeline.clips)


def move_clip(timeline: TimelineSpec, clip_id: str, track: int,
              start: float) -> TimelineSpec:
    clip = timeline.find(clip_id)
    if clip is None:
        raise KeyError(f"unknown clip: {clip_id}")
    if track < 0:
        raise ValueError("track must be >= 0")
    updated = replace(clip, track=int(track), start=max(0.0, float(start)))
    return timeline.with_clips(
        updated if item.id == clip_id else item for item in timeline.clips)


def split_clip(timeline: TimelineSpec, clip_id: str,
               at: float) -> TimelineSpec:
    clip = timeline.find(clip_id)
    if clip is None:
        raise KeyError(f"unknown clip: {clip_id}")
    if not (clip.start < at < clip.end):
        raise ValueError("split point must be inside the clip")
    left = replace(clip, duration=at - clip.start)
    right = replace(
        clip, id=f"{clip.id}_b", start=at,
        in_point=clip.in_point + (at - clip.start),
        duration=clip.end - at)
    output = []
    for item in timeline.clips:
        if item.id == clip_id:
            output.extend([left, right])
        else:
            output.append(item)
    return timeline.with_clips(output)


class CommandStack:
    """Reversible timeline commands with bounded history."""

    def __init__(self, timeline: TimelineSpec, limit: int = 200):
        self.timeline = timeline
        self.limit = max(1, int(limit))
        self._undo: list[TimelineSpec] = []
        self._redo: list[TimelineSpec] = []

    def apply(self, new_timeline: TimelineSpec) -> None:
        self._undo.append(self.timeline)
        self._undo = self._undo[-self.limit:]
        self._redo.clear()
        self.timeline = new_timeline

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.timeline)
        self.timeline = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.timeline)
        self.timeline = self._redo.pop()
        return True
