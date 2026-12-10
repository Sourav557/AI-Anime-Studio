"""Human feedback store and shot preference ranker."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List


class FeedbackStore:
    def __init__(self, path: str):
        self.path = Path(path)
        self.rows: List[dict] = []
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    self.rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    def record(self, line_id: str, shot_id: str, rating: int,
               note: str = "") -> None:
        if rating not in (-1, 0, 1):
            raise ValueError("rating must be -1, 0 or 1")
        row = {"line_id": line_id, "shot_id": shot_id,
               "rating": rating, "note": note}
        self.rows.append(row)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def bias(self) -> Dict[str, float]:
        scores: Dict[str, float] = {}
        for row in self.rows:
            scores[row["shot_id"]] = scores.get(row["shot_id"], 0.0) \
                + float(row["rating"])
        return scores

    def rank(self, shots) -> List:
        bias = self.bias()
        return sorted(shots, key=lambda shot: (
            -bias.get(shot.id, 0.0), -shot.quality, shot.start))
