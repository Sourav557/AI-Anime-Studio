"""Accuracy metrics for panel detection, shot detection, and structured analysis."""
import argparse
import json
from typing import Iterable, List, Sequence, Tuple

Box = Tuple[float, float, float, float]


def box_iou(a: Box, b: Box) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    left = max(ax, bx)
    top = max(ay, by)
    right = min(ax + aw, bx + bw)
    bottom = min(ay + ah, by + bh)
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    union = max(0.0, aw * ah) + max(0.0, bw * bh) - intersection
    return intersection / union if union > 0 else 0.0


def panel_detection_f1(
    ground_truth: Sequence[Box],
    predicted: Sequence[Box],
    iou_threshold: float = 0.5,
) -> dict:
    unmatched = list(range(len(ground_truth)))
    true_positive = 0
    for pred in predicted:
        best_index = None
        best_iou = 0.0
        for index in unmatched:
            score = box_iou(pred, ground_truth[index])
            if score > best_iou:
                best_iou = score
                best_index = index
        if best_index is not None and best_iou >= iou_threshold:
            true_positive += 1
            unmatched.remove(best_index)
    false_positive = len(predicted) - true_positive
    false_negative = len(ground_truth) - true_positive
    precision = true_positive / (true_positive + false_positive) if predicted else 0.0
    recall = true_positive / (true_positive + false_negative) if ground_truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": precision, "recall": recall, "f1": f1,
        "true_positive": true_positive, "false_positive": false_positive,
        "false_negative": false_negative,
    }


def shot_boundary_f1(
    ground_truth: Sequence[float],
    predicted: Sequence[float],
    tolerance: float = 0.5,
) -> dict:
    matched_gt = set()
    true_positive = 0
    for time in predicted:
        for index, target in enumerate(ground_truth):
            if index not in matched_gt and abs(time - target) <= tolerance:
                matched_gt.add(index)
                true_positive += 1
                break
    false_positive = len(predicted) - true_positive
    false_negative = len(ground_truth) - true_positive
    precision = true_positive / (true_positive + false_positive) if predicted else 0.0
    recall = true_positive / (true_positive + false_negative) if ground_truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": precision, "recall": recall, "f1": f1,
        "true_positive": true_positive, "false_positive": false_positive,
        "false_negative": false_negative,
    }


def analysis_coverage(observations: Iterable[dict]) -> dict:
    rows = list(observations)
    if not rows:
        return {"structured": 0.0, "average_confidence": 0.0, "count": 0}
    structured = sum(1 for row in rows if row.get("summary") and "confidence" in row)
    confidence = sum(float(row.get("confidence", 0.0)) for row in rows) / len(rows)
    return {
        "structured": structured / len(rows),
        "average_confidence": confidence,
        "count": len(rows),
    }


def _load_json(path: str):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate perception outputs")
    parser.add_argument("--ground-truth", required=True, help="Ground-truth JSON")
    parser.add_argument("--predicted", required=True, help="Predicted JSON")
    parser.add_argument("--iou", type=float, default=0.5)
    args = parser.parse_args()
    truth = _load_json(args.ground_truth)
    predicted = _load_json(args.predicted)
    result = panel_detection_f1(
        [tuple(box) for box in truth.get("panels", [])],
        [tuple(box) for box in predicted.get("panels", [])],
        iou_threshold=args.iou,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
