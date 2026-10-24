"""Confidence calibration for heuristic panel scores."""
import json
from typing import List, Sequence, Tuple


class ConfidenceCalibrator:
    """Small monotonic bin calibrator trained on (raw score, correct) pairs."""

    def __init__(self, bins: List[Tuple[float, float]]):
        self.bins = bins

    @classmethod
    def fit(cls, scores: Sequence[float], outcomes: Sequence[bool], bin_count: int = 10):
        if len(scores) != len(outcomes):
            raise ValueError("scores and outcomes must have the same length")
        if not scores:
            raise ValueError("Cannot calibrate without samples.")
        pairs = sorted(zip(scores, outcomes))
        size = max(1, len(pairs) // max(1, bin_count))
        bins = []
        for start in range(0, len(pairs), size):
            chunk = pairs[start:start + size]
            if not chunk:
                continue
            upper = max(score for score, _ in chunk)
            mean = sum(1.0 for _, ok in chunk if ok) / len(chunk)
            bins.append((float(upper), float(mean)))
        if not bins:
            bins = [(1.0, sum(1.0 for ok in outcomes if ok) / len(outcomes))]
        return cls(bins)

    def calibrate(self, score: float) -> float:
        score = max(0.0, min(1.0, float(score)))
        for upper, value in self.bins:
            if score <= upper:
                return max(0.0, min(1.0, value))
        return max(0.0, min(1.0, self.bins[-1][1]))

    def to_dict(self):
        return {"bins": [list(row) for row in self.bins]}

    @classmethod
    def from_dict(cls, data):
        return cls([(float(upper), float(value)) for upper, value in data["bins"]])

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)

    @classmethod
    def load(cls, path: str) -> "ConfidenceCalibrator":
        with open(path, "r", encoding="utf-8-sig") as handle:
            return cls.from_dict(json.load(handle))
