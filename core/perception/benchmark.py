"""Benchmark manifest validation and metric aggregation."""
import argparse
import json
import os
from typing import Any, Dict, List

from core.perception.evaluation import panel_detection_f1, shot_boundary_f1


def load_manifest(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def validate_manifest(manifest: Dict[str, Any]) -> List[str]:
    errors = []
    if not manifest.get("name"):
        errors.append("Manifest needs a name.")
    cases = manifest.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("Manifest needs a non-empty cases list.")
        return errors
    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        if not case.get("id"):
            errors.append(f"{prefix} needs an id.")
        if case.get("kind") not in ("video", "comic"):
            errors.append(f"{prefix} kind must be video or comic.")
        if not case.get("media"):
            errors.append(f"{prefix} needs media.")
        elif not os.path.exists(case["media"]):
            errors.append(f"{prefix} media not found: {case['media']}")
        if case.get("kind") == "video" and not isinstance(case.get("shots"), list):
            errors.append(f"{prefix} video needs a shots list.")
        if case.get("kind") == "comic" and not isinstance(case.get("panels"), list):
            errors.append(f"{prefix} comic needs a panels list (boxes per page).")
    return errors


def evaluate_manifest(manifest: Dict[str, Any], predictions: Dict[str, Any]) -> Dict[str, Any]:
    shot_results = []
    panel_results = []
    for case in manifest.get("cases", []):
        case_id = case["id"]
        predicted = predictions.get(case_id)
        if predicted is None:
            continue
        if case.get("kind") == "video":
            gt = [float(point) for point in case.get("shots", [])]
            pred = [float(point) for point in predicted.get("shots", [])]
            shot_results.append(shot_boundary_f1(gt, pred, tolerance=case.get("tolerance", 0.5)))
        elif case.get("kind") == "comic":
            gt_boxes = [tuple(box) for box in case.get("panels", [])]
            pred_boxes = [tuple(box) for box in predicted.get("panels", [])]
            panel_results.append(panel_detection_f1(gt_boxes, pred_boxes))
    def average(results, key):
        return sum(row[key] for row in results) / len(results) if results else 0.0
    return {
        "shots": {
            "cases": len(shot_results),
            "f1": average(shot_results, "f1"),
        },
        "panels": {
            "cases": len(panel_results),
            "f1": average(panel_results, "f1"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate or score a perception benchmark")
    parser.add_argument("manifest")
    parser.add_argument("--predictions", help="JSON keyed by case id")
    args = parser.parse_args()
    manifest = load_manifest(args.manifest)
    errors = validate_manifest(manifest)
    if errors:
        print("Benchmark is invalid:")
        for error in errors:
            print(" -", error)
        return 1
    print(f"Benchmark valid: {manifest['name']} ({len(manifest['cases'])} cases)")
    if args.predictions:
        print(json.dumps(evaluate_manifest(manifest, load_manifest(args.predictions)), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
