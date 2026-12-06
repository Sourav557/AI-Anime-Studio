"""Typed AI edit operations with preview, cost and inverse.

Agents never mutate project JSON directly. They emit an OperationEnvelope,
which can be previewed, costed, applied and reverted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import uuid


@dataclass(frozen=True)
class CostEstimate:
    amount: float = 0.0
    currency: str = "USD"
    seconds: float = 0.0
    billable: bool = False
    note: str = ""

    def label(self) -> str:
        if not self.billable:
            return f"local / no metered cost ({self.note or 'local provider'})"
        return f"~{self.currency} {self.amount:.4f}"


@dataclass
class OperationEnvelope:
    kind: str
    target: str
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)
    affected: list[str] = field(default_factory=list)
    confidence: float = 1.0
    cost: CostEstimate = field(default_factory=CostEstimate)
    reversible: bool = True
    created_by: str = "agent"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def preview_lines(self) -> list[str]:
        lines = [
            f"{self.kind} · {self.target}",
            f"confidence {self.confidence:.0%} · cost {self.cost.label()}",
            f"affected {len(self.affected)} object(s)",
        ]
        for key in self.affected:
            lines.append(
                f"{key}: {self.before.get(key, '')!r} → "
                f"{self.after.get(key, '')!r}")
        return lines

    def inverse(self) -> "OperationEnvelope":
        if not self.reversible:
            raise ValueError(f"{self.kind} is not reversible")
        return OperationEnvelope(
            kind=f"revert_{self.kind}", target=self.target,
            before=dict(self.after), after=dict(self.before),
            affected=list(self.affected), confidence=self.confidence,
            cost=CostEstimate(note="undo"), created_by="undo")

    def to_dict(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "target": self.target,
            "before": dict(self.before), "after": dict(self.after),
            "affected": list(self.affected),
            "confidence": self.confidence,
            "cost": {
                "amount": self.cost.amount, "currency": self.cost.currency,
                "seconds": self.cost.seconds, "billable": self.cost.billable,
                "note": self.cost.note,
            },
            "reversible": self.reversible, "created_by": self.created_by,
            "created_at": self.created_at,
        }


def narration_operation(project, index, beat_id: str, text: str,
                        provider: str = "edge",
                        cost_per_million_chars: float = 0.0
                        ) -> OperationEnvelope:
    """Build a reversible beat-level narration operation without applying it."""
    beat = next((item for item in index.beats if item.id == beat_id), None)
    if beat is None:
        raise KeyError(f"unknown beat: {beat_id}")
    segments = {f"shot_{segment.id}": segment
                for segment in getattr(project, "segments", []) or []}
    before = {}
    affected = []
    for shot_id in beat.shot_ids:
        segment = segments.get(shot_id)
        if segment is None:
            continue
        before[str(segment.id)] = segment.narration
        affected.append(str(segment.id))
    chars = len(text) * max(1, len(affected))
    billable = cost_per_million_chars > 0
    cost = CostEstimate(
        amount=(chars / 1_000_000.0) * cost_per_million_chars,
        seconds=chars / 14.0, billable=billable, note=provider)
    return OperationEnvelope(
        kind="replace_narration", target=beat_id, before=before,
        after={key: text for key in affected}, affected=affected,
        confidence=1.0, cost=cost, created_by="agent")


def apply_operation(project, operation: OperationEnvelope) -> None:
    if operation.kind in ("reframe", "revert_reframe"):
        segment_id = operation.target.replace("shot_", "")
        segment = next((item for item in getattr(project, "segments", []) or []
                        if str(item.id) == segment_id), None)
        if segment is not None:
            effects = dict(segment.analysis_data.get("effects", {}))
            effects["crop_box"] = operation.after.get("crop_box")
            segment.analysis_data["effects"] = effects
        return
    if operation.kind in ("translate_narration", "revert_translate_narration"):
        segments = {str(segment.id): segment
                    for segment in getattr(project, "segments", []) or []}
        for key, value in operation.after.items():
            segment = segments.get(str(key))
            if segment is not None:
                segment.narration = str(value)
                segment.voice_outdated = True
        return
    if operation.kind not in ("replace_narration", "revert_replace_narration"):
        raise ValueError(f"unsupported operation: {operation.kind}")
    segments = {str(segment.id): segment
                for segment in getattr(project, "segments", []) or []}
    for key, value in operation.after.items():
        segment = segments.get(str(key))
        if segment is None:
            continue
        segment.narration = str(value)
        segment.voice_outdated = True


def short_operation(beat_id: str, aspect: str = "9:16") -> OperationEnvelope:
    return OperationEnvelope(
        kind="render_short", target=beat_id,
        after={"aspect": aspect}, affected=[beat_id],
        confidence=1.0, cost=CostEstimate(note="local render"),
        created_by="agent")


_REFRAME_BOX = {
    "9:16": [0.21875, 0.0, 0.5625, 1.0],
    "1:1": [0.125, 0.0, 0.75, 1.0],
    "4:5": [0.1, 0.0, 0.8, 1.0],
}


def reframe_operation(shot_id: str, aspect: str = "9:16"
                      ) -> OperationEnvelope:
    box = _REFRAME_BOX.get(aspect)
    if box is None:
        raise ValueError(f"unsupported reframe aspect: {aspect}")
    return OperationEnvelope(
        kind="reframe", target=shot_id,
        after={"crop_box": list(box), "aspect": aspect},
        affected=[shot_id], confidence=0.9,
        cost=CostEstimate(note="local crop"), created_by="agent")
