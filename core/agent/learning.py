"""Persistent editing outcomes that teach the planner a project's taste.

This is outcome learning, not model fine-tuning: every agent run stores the
request, tool usage, plan summary, critic score and the editor's decision.  The
next planner prompt receives high-reward examples and rejected patterns.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Dict, Iterable, List


def default_learning_path(project_path: str | None) -> str:
    if project_path:
        base = os.path.dirname(os.path.abspath(project_path))
    else:
        base = os.path.expanduser("~")
    return os.path.join(base, ".anime_ai_studio", "agent_learning.json")


class LearningStore:
    """Atomic JSON store for editing outcomes and preferences."""

    def __init__(self, path: str, data: Dict[str, Any] | None = None):
        self.path = path
        if data is None and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = None
        self.data = data or {"version": 1, "runs": []}

    @classmethod
    def load(cls, project_path: str | None) -> "LearningStore":
        path = default_learning_path(project_path)
        data: Dict[str, Any] = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("version", 1)
        data.setdefault("runs", [])
        return cls(path=path, data=data)

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, self.path)

    @property
    def runs(self) -> List[Dict[str, Any]]:
        return [run for run in self.data.get("runs", [])
                if isinstance(run, dict)]

    def begin_run(self, request: str, summary: str,
                  style: Dict[str, Any] | None = None,
                  tools: Iterable[str] = (),
                  skill_ids: Iterable[str] = (),
                  changes: Iterable[str] = (),
                  issues: Iterable[Dict[str, Any]] = (),
                  critic: Dict[str, Any] | None = None) -> str:
        """Record a plan awaiting the editor's decision."""
        run_id = "run_" + uuid.uuid4().hex[:12]
        critic_score = None
        if critic:
            try:
                critic_score = round(float(critic.get("weighted")), 2)
            except (TypeError, ValueError):
                critic_score = None
        self.data.setdefault("runs", []).append({
            "run_id": run_id,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "request": str(request or "").strip(),
            "summary": str(summary or "").strip(),
            "style": {
                str(key): value for key, value in (style or {}).items()
                if isinstance(value, (str, int, float, bool))},
            "tools": sorted({str(tool) for tool in tools}),
            "skill_ids": sorted({str(skill) for skill in skill_ids}),
            "changes": [str(change) for change in changes][:40],
            "issues": [dict(issue) for issue in issues][:20],
            "critic_score": critic_score,
            "accepted": None,
            "note": "",
            "reward": None,
            "decided": "",
        })
        self.data["runs"] = self.runs[-500:]
        self.save()
        return run_id

    def record_feedback(self, run_id: str, accepted: bool,
                        note: str = "") -> Dict[str, Any]:
        """Store an accepted/rejected decision and return the updated lesson."""
        for run in self.runs:
            if run.get("run_id") != run_id:
                continue
            run["accepted"] = bool(accepted)
            run["note"] = str(note or "").strip()
            run["decided"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            critic = run.get("critic_score")
            quality = float(critic) / 10.0 if isinstance(critic, (int, float)) else 0.5
            run["reward"] = round(
                (1.0 if accepted else -1.0) * (0.5 + 0.5 * max(0.0, min(1.0, quality))),
                3)
            self.save()
            return dict(run)
        raise KeyError(f"Unknown agent run: {run_id}")

    def context(self, limit: int = 5) -> Dict[str, Any]:
        """Compact learning context for the planner prompt."""
        decided = [run for run in self.runs if run.get("accepted") is not None]
        accepted = [run for run in decided if run.get("accepted")]
        rejected = [run for run in decided if not run.get("accepted")]
        acceptance_rate = (len(accepted) / len(decided)) if decided else None
        tool_score: Dict[str, int] = {}
        for run in decided:
            delta = 1 if run.get("accepted") else -1
            for tool in run.get("tools", []):
                tool_score[str(tool)] = tool_score.get(str(tool), 0) + delta
        preferred_tools = [
            tool for tool, score in sorted(
                tool_score.items(), key=lambda item: (-item[1], item[0]))
            if score > 0
        ][:8]
        style_counts: Dict[str, Dict[str, int]] = {}
        for run in accepted:
            for key, value in (run.get("style") or {}).items():
                key_values = style_counts.setdefault(str(key), {})
                key_values[str(value)] = key_values.get(str(value), 0) + 1
        preferred_style = {
            key: max(values.items(), key=lambda item: item[1])[0]
            for key, values in style_counts.items()
        }

        def lesson(run: Dict[str, Any]) -> Dict[str, Any]:
            return {
                "request": run.get("request", ""),
                "summary": run.get("summary", ""),
                "note": run.get("note", ""),
                "tools": run.get("tools", []),
                "reward": run.get("reward"),
                "critic_score": run.get("critic_score"),
                "changes": run.get("changes", [])[:6],
            }

        return {
            "decisions": len(decided),
            "acceptance_rate": (round(acceptance_rate, 3)
                                if acceptance_rate is not None else None),
            "preferred_tools": preferred_tools,
            "preferred_style": preferred_style,
            "successful_edits": [lesson(run) for run in accepted[-limit:]],
            "avoid_edits": [lesson(run) for run in rejected[-limit:]],
        }

    def status(self) -> Dict[str, Any]:
        decisions = [run for run in self.runs if run.get("accepted") is not None]
        return {
            "path": self.path,
            "runs": len(self.runs),
            "decisions": len(decisions),
            "accepted": sum(1 for run in decisions if run.get("accepted")),
            "rejected": sum(1 for run in decisions if not run.get("accepted")),
            "pending": sum(1 for run in self.runs if run.get("accepted") is None),
        }
