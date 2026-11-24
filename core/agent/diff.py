"""Clip-level before/after diff for agent edits."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from core.editor.model import Timeline


@dataclass
class DiffRow:
    kind: str
    clip_id: int
    field: str
    before: object
    after: object


FIELDS = ("start", "duration", "track", "text", "transition",
          "transition_style", "volume", "speed", "angle_index")


def diff_timelines(before: Timeline, after: Timeline) -> List[DiffRow]:
    old = {clip.id: clip for clip in before.clips}
    new = {clip.id: clip for clip in after.clips}
    rows: List[DiffRow] = []
    for clip_id in sorted(set(old) | set(new)):
        if clip_id not in old:
            rows.append(DiffRow("added", clip_id, "clip", "", "added"))
            continue
        if clip_id not in new:
            rows.append(DiffRow("removed", clip_id, "clip", "present", ""))
            continue
        left, right = old[clip_id], new[clip_id]
        for field in FIELDS:
            a = getattr(left, field, None)
            b = getattr(right, field, None)
            if a != b:
                rows.append(DiffRow("changed", clip_id, field, a, b))
        if left.effects != right.effects:
            rows.append(DiffRow(
                "changed", clip_id, "effects", left.effects, right.effects))
    return rows
