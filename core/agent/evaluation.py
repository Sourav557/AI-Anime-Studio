"""Independent evaluation of agent plans using explicit rubric labels.

This does not call a judge model. A case declares required and forbidden tools,
duration limits and the minimum number of changes. Optional human labels are
stored separately so a dataset can be audited.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List


@dataclass(frozen=True)
class EvalCase:
    id: str
    prompt: str
    required_tools: tuple = ()
    forbidden_tools: tuple = ()
    max_duration: float | None = None
    min_changes: int = 0
    label: str = ""  # optional human label: accept / revise

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "prompt": self.prompt,
            "required_tools": list(self.required_tools),
            "forbidden_tools": list(self.forbidden_tools),
            "max_duration": self.max_duration,
            "min_changes": self.min_changes, "label": self.label,
        }


def load_cases(path: str) -> List[EvalCase]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    rows = data.get("cases", data) if isinstance(data, dict) else data
    cases = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("prompt"):
            continue
        cases.append(EvalCase(
            id=str(row.get("id", len(cases) + 1)),
            prompt=str(row["prompt"]),
            required_tools=tuple(str(tool) for tool in row.get(
                "required_tools", [])),
            forbidden_tools=tuple(str(tool) for tool in row.get(
                "forbidden_tools", [])),
            max_duration=(float(row["max_duration"])
                          if row.get("max_duration") is not None else None),
            min_changes=int(row.get("min_changes", 0) or 0),
            label=str(row.get("label", "")),
        ))
    return cases


@dataclass
class EvalResult:
    case: EvalCase
    passed: bool
    score: float
    reasons: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    duration: float = 0.0
    changes: int = 0
    issues: List[Dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.case.id, "prompt": self.case.prompt,
            "passed": self.passed, "score": self.score,
            "reasons": self.reasons, "tools": self.tools,
            "duration": self.duration, "changes": self.changes,
            "issues": self.issues,
        }


def score_result(case: EvalCase, result) -> EvalResult:
    tools = list(getattr(result, "tools", []) or [])
    issues = list(getattr(result, "issues", []) or [])
    duration = float(getattr(
        getattr(result, "timeline", None), "duration", 0.0) or 0.0)
    changes = int(len(getattr(result, "changes", []) or []))
    reasons: List[str] = []
    score = 10.0
    errors = [issue for issue in issues
              if issue.get("severity") == "error"]
    if errors:
        score -= 5.0
        reasons.append(f"{len(errors)} execution error(s)")
    for tool in case.required_tools:
        if tool not in tools:
            score -= 2.5
            reasons.append(f"missing required tool {tool}")
    for tool in case.forbidden_tools:
        if tool in tools:
            score -= 3.0
            reasons.append(f"forbidden tool {tool}")
    if case.max_duration is not None and duration > case.max_duration + 0.5:
        over = duration - case.max_duration
        score -= min(4.0, 1.0 + over / max(1.0, case.max_duration) * 4.0)
        reasons.append(
            f"duration {duration:.1f}s exceeds {case.max_duration:.1f}s")
    if changes < case.min_changes:
        score -= 1.5
        reasons.append(f"only {changes} change(s), expected {case.min_changes}")
    passed = (not errors and score >= 6.0 and changes >= case.min_changes)
    if case.label == "accept" and not passed:
        reasons.append("human label was accept")
    if case.label == "revise" and passed:
        passed = False
        reasons.append("human label was revise")
    return EvalResult(
        case=case, passed=passed, score=round(max(0.0, score), 2),
        reasons=reasons, tools=tools, duration=duration,
        changes=changes, issues=issues)


def run_cases(agent, project, timeline, cases: Iterable[EvalCase]) -> List[EvalResult]:
    results = []
    for case in cases:
        result = agent.run(
            case.prompt, project, timeline, project_path=None,
            max_rounds=1, max_repairs=1)
        results.append(score_result(case, result))
    return results


def summarize(results: Iterable[EvalResult]) -> Dict[str, Any]:
    rows = list(results)
    total = len(rows)
    return {
        "cases": total,
        "passed": sum(1 for row in rows if row.passed),
        "score": round(sum(row.score for row in rows) / total, 2) if total else 0.0,
        "results": [row.as_dict() for row in rows],
    }
