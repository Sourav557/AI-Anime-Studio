"""Roll / slip / slide editing operations (Premiere trim family).

Pure timeline math, UI-free. Every op clamps to what the neighboring
clips and source media allow and returns the delta actually applied
(0.0 when the edit is impossible), so callers can report honestly
instead of pretending the full drag happened.

* Roll: move the edit point between two adjacent clips. Total
  duration and everything downstream stay put.
* Slip: move the source window inside a clip. Timeline position and
  duration stay put; ``in_point`` shifts.
* Slide: move a clip along the timeline while its neighbors absorb
  the change (previous tail / next head). The clip's own duration
  and source window stay put.

Deltas are timeline seconds. Source-time shifts multiply by clip
speed, matching ``TimelineClip.trim_start``.
"""
from __future__ import annotations

from typing import Optional, Tuple

MIN_DURATION = 0.1
_EPS = 1e-6


def neighbors(timeline, clip) -> Tuple[Optional[object], Optional[object]]:
    """Previous/next clip on the same track (by start), or None."""
    same = sorted(
        (c for c in timeline.clips
         if c.track == clip.track and c.id != clip.id),
        key=lambda c: c.start)
    prev = None
    nxt = None
    for other in same:
        if other.end <= clip.start + _EPS:
            prev = other
        elif other.start >= clip.end - _EPS and nxt is None:
            nxt = other
    return prev, nxt


def _adjacent(a_end: float, b_start: float) -> bool:
    return abs(a_end - b_start) <= 0.01


def roll_edit(timeline, clip_id: int, delta: float,
              edge: str = "tail") -> float:
    """Roll the edit point at ``clip``'s tail (or head) by ``delta``.

    Tail: positive delta extends the clip into its successor.
    Head: positive delta moves the shared edit point later (clip
    head trims, predecessor extends). Requires an adjacent neighbor.
    """
    clip = timeline.find(clip_id)
    if clip is None or not delta:
        return 0.0
    prev, nxt = neighbors(timeline, clip)
    if edge == "head":
        if prev is None or not _adjacent(prev.end, clip.start):
            return 0.0
        # delta>0: prev grows, clip head moves later.
        lo = max(-(prev.duration - MIN_DURATION),
                 -(clip.in_point / max(0.05, clip.speed)))
        hi = clip.duration - MIN_DURATION
        applied = max(lo, min(hi, float(delta)))
        if abs(applied) < _EPS:
            return 0.0
        prev.duration += applied
        clip.start += applied
        clip.duration -= applied
        clip.in_point = max(
            0.0, clip.in_point + applied * max(0.05, clip.speed))
        timeline._sort()
        return applied
    if nxt is None or not _adjacent(clip.end, nxt.start):
        return 0.0
    # delta>0: clip grows, successor head moves later.
    lo = -(clip.duration - MIN_DURATION)
    hi = min(nxt.duration - MIN_DURATION,
             nxt.in_point / max(0.05, nxt.speed)
             if delta < 0 else nxt.duration - MIN_DURATION)
    # Moving the point earlier (delta<0) also needs successor source
    # headroom: its in_point would go negative.
    if delta < 0:
        lo = max(lo, -nxt.in_point / max(0.05, nxt.speed))
    applied = max(lo, min(hi, float(delta)))
    if abs(applied) < _EPS:
        return 0.0
    clip.duration += applied
    nxt.start += applied
    nxt.duration -= applied
    nxt.in_point = max(
        0.0, nxt.in_point + applied * max(0.05, nxt.speed))
    timeline._sort()
    return applied


def slip_edit(timeline, clip_id: int, delta: float,
              source_total: Optional[float] = None) -> float:
    """Slip the source window by ``delta`` timeline seconds.

    ``source_total`` (full source duration, when the caller probed
    it) clamps the tail; without it only the head (in_point >= 0)
    is clamped, which is stated rather than guessed.
    """
    clip = timeline.find(clip_id)
    if clip is None or not delta:
        return 0.0
    speed = max(0.05, clip.speed)
    lo = -clip.in_point / speed
    hi = float(delta)
    if source_total:
        span = clip.duration * speed
        hi = max(lo, (float(source_total) - span - clip.in_point) / speed)
    applied = max(lo, min(hi, float(delta)))
    if abs(applied) < _EPS:
        return 0.0
    clip.in_point = max(0.0, clip.in_point + applied * speed)
    return applied


def slide_edit(timeline, clip_id: int, delta: float) -> float:
    """Slide ``clip`` by ``delta``; adjacent neighbors absorb it.

    A neighbor separated by a gap does not absorb: the clip simply
    moves until it would hit that neighbor (or time zero).
    """
    clip = timeline.find(clip_id)
    if clip is None or not delta:
        return 0.0
    prev, nxt = neighbors(timeline, clip)
    lo = -clip.start
    hi = float(delta)
    if prev is not None:
        if _adjacent(prev.end, clip.start):
            lo = max(lo, -(prev.duration - MIN_DURATION))
        else:
            lo = max(lo, prev.end - clip.start)
    if nxt is not None:
        if _adjacent(clip.end, nxt.start):
            hi = min(hi, nxt.duration - MIN_DURATION)
            if delta < 0:
                lo = max(lo, -nxt.in_point / max(0.05, nxt.speed))
        else:
            hi = min(hi, nxt.start - clip.end)
    applied = max(lo, min(hi, float(delta)))
    if abs(applied) < _EPS:
        return 0.0
    if prev is not None and _adjacent(prev.end, clip.start):
        prev.duration += applied
    if nxt is not None and _adjacent(clip.end, nxt.start):
        nxt.start += applied
        nxt.duration -= applied
        nxt.in_point = max(
            0.0, nxt.in_point + applied * max(0.05, nxt.speed))
    clip.start += applied
    timeline._sort()
    return applied
