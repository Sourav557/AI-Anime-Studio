"""Small learned preference ranker for alternative edit plans.

This is our own model: online linear scoring over inspectable candidate
features. It is trained from which candidate an editor keeps or rejects.
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, Iterable, List

FEATURES = ("errors", "duration_error", "dropped_face", "changes",
            "no_change")


def ranker_path(project_path: str | None) -> str:
    if project_path:
        base = os.path.dirname(os.path.abspath(project_path))
        stem = os.path.splitext(os.path.basename(project_path))[0] or "project"
        name = f"{stem}.preference_ranker.json"
    else:
        base = os.path.expanduser("~")
        name = "preference_ranker.json"
    return os.path.join(base, ".anime_ai_studio", name)


class PreferenceRanker:
    def __init__(self, path: str, weights: Dict[str, float] | None = None):
        self.path = path
        self.weights = {
            "errors": -1.8,
            "duration_error": -1.0,
            "dropped_face": -0.8,
            "changes": 0.04,
            "no_change": -0.8,
        }
        if weights:
            for key, value in weights.items():
                if key in self.weights:
                    self.weights[key] = float(value)

    @classmethod
    def load(cls, project_path: str | None) -> "PreferenceRanker":
        path = ranker_path(project_path)
        weights = None
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict) and isinstance(
                        data.get("weights"), dict):
                    weights = data["weights"]
            except (OSError, ValueError):
                pass
        return cls(path, weights)

    def save(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump({"weights": self.weights}, handle, indent=2)
        os.replace(temporary, self.path)

    def predict(self, features: Dict[str, Any]) -> float:
        total = 0.0
        for key in FEATURES:
            try:
                total += self.weights[key] * float(features.get(key, 0.0))
            except (TypeError, ValueError):
                continue
        return round(total, 4)

    @staticmethod
    def _features(score: Dict[str, Any]) -> Dict[str, float]:
        errors = float(score.get("errors", 0) or 0)
        duration = float(score.get("duration", 0) or 0)
        target = float(score.get("desired", 0) or 0)
        duration_error = (abs(duration - target) / max(1.0, target)
                          if target else 0.0)
        return {
            "errors": errors,
            "duration_error": duration_error,
            "dropped_face": float(score.get("dropped_face", 0) or 0),
            "changes": float(score.get("changes", 0) or 0),
            "no_change": 1.0 if not score.get("changes") else 0.0,
        }

    def bootstrap_from_runs(self, runs: Iterable[Dict[str, Any]],
                            rate: float = 0.04) -> int:
        """Initialize the ranker from historical agent outcomes."""
        used = 0
        for run in runs:
            if run.get("accepted") is None:
                continue
            issues = run.get("issues")
            errors = sum(1 for issue in (issues or [])
                         if isinstance(issue, dict)
                         and issue.get("severity") == "error")
            changes = len(run.get("changes") or [])
            features = {
                "errors": errors, "duration_error": 0.0,
                "dropped_face": 0.0, "changes": changes,
                "no_change": 1.0 if changes == 0 else 0.0,
            }
            label = 1.0 if run.get("accepted") else 0.0
            prediction = 1.0 / (1.0 + math.exp(-self.predict(features)))
            error = label - prediction
            for key in FEATURES:
                self.weights[key] = round(
                    self.weights[key] + rate * error * features[key], 4)
            used += 1
        if used:
            self.save()
        return used

    def learn(self, candidates: Iterable[Dict[str, Any]], chosen: int,
              accepted: bool, rate: float = 0.08) -> None:
        rows = list(candidates)
        if not rows or chosen < 0 or chosen >= len(rows):
            return
        for index, row in enumerate(rows):
            if index == chosen:
                label = 1.0 if accepted else 0.0
            else:
                # The unchosen alternatives are weak negatives/positives.
                label = 0.0 if accepted else 1.0
            vector = self._features(row)
            prediction = 1.0 / (1.0 + math.exp(-self.predict(vector)))
            error = label - prediction
            for key in FEATURES:
                self.weights[key] = round(
                    self.weights[key] + rate * error * vector[key], 4)
        self.save()
