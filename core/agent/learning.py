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
from collections import Counter
from typing import Any, Dict, Iterable, List

from core.agent.statefile import locked_state, write_json_atomic


def default_learning_path(project_path: str | None) -> str:
    if project_path:
        base = os.path.dirname(os.path.abspath(project_path))
        stem = os.path.splitext(os.path.basename(project_path))[0]
        name = (stem.replace(os.sep, "_").strip()[:80] or "project")
        filename = f"{name}.agent_learning.json"
    else:
        base = os.path.expanduser("~")
        filename = "agent_learning.json"
    return os.path.join(base, ".anime_ai_studio", filename)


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

    @staticmethod
    def _read(path: str) -> Dict[str, Any] | None:
        if not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                value = json.load(handle)
            return value if isinstance(value, dict) else None
        except (OSError, ValueError):
            return None

    def _merged_runs(self, current: Dict[str, Any] | None) -> List[Dict[str, Any]]:
        local = {run.get("run_id"): run for run in self.runs
                 if run.get("run_id")}
        if current:
            for external in current.get("runs", []):
                if not isinstance(external, dict):
                    continue
                run_id = external.get("run_id")
                if not run_id:
                    continue
                existing = local.get(run_id)
                if existing is None:
                    local[run_id] = external
                    continue
                # A decision made elsewhere wins over a pending local copy.
                if (existing.get("accepted") is None
                        and external.get("accepted") is not None):
                    local[run_id] = external
                elif (existing.get("accepted") is not None
                      and external.get("accepted") is not None
                      and str(external.get("decided", ""))
                      > str(existing.get("decided", ""))):
                    local[run_id] = external
        ordered = sorted(local.values(),
                         key=lambda run: str(run.get("created", "")))
        return ordered[-500:]

    def save(self) -> None:
        with locked_state(self.path):
            current = self._read(self.path)
            self.data["runs"] = self._merged_runs(current)
            write_json_atomic(self.path, self.data)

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
            "request": str(request or "").strip()[:2000],
            "summary": str(summary or "").strip()[:2000],
            "style": {
                str(key)[:60]: (value[:200] if isinstance(value, str) else value)
                for key, value in (style or {}).items()
                if isinstance(value, (str, int, float, bool))},
            "tools": sorted({str(tool) for tool in tools})[:80],
            "skill_ids": sorted({str(skill) for skill in skill_ids})[:80],
            "changes": [str(change)[:300] for change in changes][:40],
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
            run["note"] = str(note or "").strip()[:1000]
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
            tools = run.get("tools")
            if not isinstance(tools, list):
                continue
            for tool in tools:
                tool_score[str(tool)] = tool_score.get(str(tool), 0) + delta
        preferred_tools = [
            tool for tool, score in sorted(
                tool_score.items(), key=lambda item: (-item[1], item[0]))
            if score > 0
        ][:8]
        style_counts: Dict[str, Dict[str, int]] = {}
        for run in accepted:
            style = run.get("style")
            if not isinstance(style, dict):
                continue
            for key, value in style.items():
                key_values = style_counts.setdefault(str(key), {})
                key_values[str(value)] = key_values.get(str(value), 0) + 1
        preferred_style = {
            key: max(values.items(), key=lambda item: item[1])[0]
            for key, values in style_counts.items()
        }

        def lesson(run: Dict[str, Any]) -> Dict[str, Any]:
            changes = run.get("changes")
            tools = run.get("tools")
            return {
                "request": run.get("request", ""),
                "summary": run.get("summary", ""),
                "note": run.get("note", ""),
                "tools": tools if isinstance(tools, list) else [],
                "reward": run.get("reward"),
                "critic_score": run.get("critic_score"),
                "changes": changes[:6] if isinstance(changes, list) else [],
            }

        note_counts = Counter(
            str(run.get("note", "")).strip().lower()
            for run in rejected if str(run.get("note", "")).strip())
        caution_tools: Dict[str, set] = {}
        for run in rejected:
            note = str(run.get("note", "")).strip().lower()
            if not note:
                continue
            tools = run.get("tools")
            if not isinstance(tools, list):
                continue
            caution_tools.setdefault(note, set()).update(
                str(tool) for tool in tools)
        cautions = [
            {"note": note, "count": count,
             "tools": sorted(caution_tools.get(note, set()))}
            for note, count in note_counts.most_common(8) if count >= 2
        ]
        return {
            "decisions": len(decided),
            "acceptance_rate": (round(acceptance_rate, 3)
                                if acceptance_rate is not None else None),
            "preferred_tools": preferred_tools,
            "preferred_style": preferred_style,
            "cautions": cautions,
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
