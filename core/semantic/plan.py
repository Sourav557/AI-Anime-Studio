"""Agent plans: ordered typed operations with cost, preview and undo."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import uuid

from core.semantic.protocol import OperationEnvelope, apply_operation


@dataclass
class PlanStep:
    operation: OperationEnvelope
    selected: bool = True
    applied: bool = False

    @property
    def cost(self) -> float:
        return self.operation.cost.amount

    def to_dict(self) -> dict:
        return {"operation": self.operation.to_dict(),
                "selected": self.selected, "applied": self.applied}


@dataclass
class AgentPlan:
    intent: str
    steps: list[PlanStep] = field(default_factory=list)
    created_by: str = "agent"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def total_cost(self) -> float:
        return sum(step.cost for step in self.steps if step.selected)

    def preview_lines(self) -> list[str]:
        lines = [f"Plan: {self.intent}",
                 f"steps {len(self.steps)} · "
                 f"estimated cost {self.total_cost:.4f}"]
        for index, step in enumerate(self.steps, 1):
            mark = "x" if step.selected else " "
            lines.append(f"[{mark}] {index}. {step.operation.kind} "
                         f"({step.operation.confidence:.0%}, "
                         f"{step.cost:.4f})")
        return lines

    def to_dict(self) -> dict:
        return {"id": self.id, "intent": self.intent,
                "created_by": self.created_by, "created_at": self.created_at,
                "steps": [step.to_dict() for step in self.steps]}


@dataclass
class PlanResult:
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    plan_id: str = ""

    def to_dict(self) -> dict:
        return {"plan_id": self.plan_id, "applied": list(self.applied),
                "skipped": list(self.skipped)}


def apply_plan(project, plan: AgentPlan,
               step_ids: list[str] | None = None,
               short_callback=None) -> PlanResult:
    wanted = set(step_ids) if step_ids is not None else None
    result = PlanResult(plan_id=plan.id)
    for step in plan.steps:
        operation = step.operation
        if not step.selected or (wanted is not None
                                 and operation.id not in wanted):
            result.skipped.append(operation.id)
            continue
        if operation.kind == "render_short":
            if short_callback is None:
                result.skipped.append(operation.id)
                continue
            short_callback(operation.target)
            step.applied = True
            result.applied.append(operation.id)
            continue
        apply_operation(project, operation)
        step.applied = True
        result.applied.append(operation.id)
    return result


def undo_plan(project, plan: AgentPlan,
              step_ids: list[str] | None = None) -> PlanResult:
    wanted = set(step_ids) if step_ids is not None else None
    result = PlanResult(plan_id=plan.id)
    for step in reversed(plan.steps):
        operation = step.operation
        if not step.applied:
            continue
        if wanted is not None and operation.id not in wanted:
            continue
        apply_operation(project, operation.inverse())
        step.applied = False
        result.applied.append(operation.id)
    return result


def record_plan(project, plan: AgentPlan) -> None:
    rows = project.settings.setdefault("agent_plans", [])
    rows.append(plan.to_dict())
