"""Recap-editing agent orchestration."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.agent.constraints import ConstraintLedger
from core.agent.planner import (
    PLANNER_SYSTEM, PlanError, build_context, build_prompt, parse_plan,
)
from core.agent.session import AgentSession
from core.agent.tools import apply_patch, tool_catalog


@dataclass
class AgentResult:
    plan: Dict[str, Any]
    timeline: Any
    changes: List[str] = field(default_factory=list)
    issues: List[Dict[str, str]] = field(default_factory=list)
    message: str = ""
    summary: str = ""
    session_dir: str = ""
    raw: str = ""


class RecapAgent:
    def __init__(self, provider, session: AgentSession | None = None):
        self.provider = provider
        self.session = session

    def _plan(self, prompt: str, context: Dict[str, Any]) -> str:
        raw = self.provider.generate_text(
            build_prompt(prompt, context), system_prompt=PLANNER_SYSTEM)
        return raw

    def run(self, user_prompt: str, project, timeline,
            style: Dict[str, Any] | None = None,
            constraints: Dict[str, Any] | None = None,
            autopilot: bool = False, max_repairs: int = 1) -> AgentResult:
        style = dict(style or {})
        ledger = ConstraintLedger.from_dict(constraints)
        context = build_context(project, timeline, style, ledger.as_dict())
        session = self.session or AgentSession(
            getattr(project, "path", None) if project else None)
        session.write("brief.json", {
            "prompt": user_prompt, "style": style,
            "constraints": ledger.as_dict(),
        })
        session.write("context.json", context)
        raw = ""
        try:
            raw = self._plan(user_prompt, context)
            plan = parse_plan(raw)
        except (PlanError, ValueError) as exc:
            return AgentResult(
                plan={}, timeline=timeline, issues=[{
                    "severity": "error", "code": "plan",
                    "message": str(exc)}],
                message=f"Planning failed: {exc}",
                session_dir=session.root, raw=raw)
        session.write("plan.json", plan)
        patch = apply_patch(timeline, plan.get("steps", []))
        issues = [{
            "severity": "error", "code": "patch", "message": error}
            for error in patch.errors]
        working = patch.timeline
        changes = list(patch.changes)
        if not issues:
            issues = ledger.verify(working)
        repairs = 0
        while autopilot and issues and repairs < max_repairs:
            repairs += 1
            repair_prompt = (
                f"Original request: {user_prompt}\n"
                f"Previous plan: {plan}\n"
                f"Verifier issues: {issues}\n"
                "Return a repair plan that fixes only these issues. "
                "Use current clip IDs from the context."
            )
            repair_context = build_context(
                project, working, style, ledger.as_dict())
            try:
                raw = self._plan(repair_prompt, repair_context)
                repair = parse_plan(raw)
            except (PlanError, ValueError) as exc:
                issues.append({
                    "severity": "error", "code": "repair",
                    "message": str(exc)})
                break
            repaired = apply_patch(working, repair.get("steps", []))
            if repaired.errors:
                issues.extend({
                    "severity": "error", "code": "patch",
                    "message": error} for error in repaired.errors)
                break
            working = repaired.timeline
            changes.extend(repaired.changes)
            session.write(f"repair_{repairs}.json", repair)
            issues = ledger.verify(working)
        result = AgentResult(
            plan=plan, timeline=working, changes=changes, issues=issues,
            message=plan.get("message", ""),
            summary=plan.get("summary", ""), session_dir=session.root,
            raw=raw)
        session.write("result.json", {
            "summary": result.summary, "message": result.message,
            "changes": result.changes, "issues": result.issues,
        })
        return result


def repair_tool_catalog() -> str:
    return tool_catalog()
