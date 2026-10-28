"""Benchmark panel detection across multiple webtoon series without gold labels."""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.panels import YOLOXOnnxDetector


def pick(items, count):
    if len(items) <= count:
        return list(items)
    return [items[round(i * (len(items) - 1) / max(1, count - 1))] for i in range(count)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--chapters", type=int, default=3)
    parser.add_argument("--pages", type=int, default=3)
    parser.add_argument("--score-threshold", type=float, default=0.3)
    parser.add_argument("--tile-height", type=int, default=1280)
    args = parser.parse_args()
    root = Path(args.root)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    detector = YOLOXOnnxDetector(
        args.model, score_threshold=args.score_threshold,
        tile_height=args.tile_height, tile_overlap=160, tile_aspect_ratio=3.0)
    rows = []
    overlays = 0
    for series in sorted(path for path in root.iterdir() if path.is_dir()):
        chapters = pick(sorted(path for path in series.iterdir() if path.is_dir()), args.chapters)
        print(f"Series {series.name}: {len(chapters)} chapters", flush=True)
        for chapter in chapters:
            pages = sorted(
                path for path in chapter.iterdir()
                if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png"))
            for page in pick(pages, args.pages):
                image = cv2.imread(str(page))
                if image is None:
                    continue
                started = time.time()
                boxes = detector.detect(str(page), min_height=20)
                elapsed = time.time() - started
                height, width = image.shape[:2]
                full_width = sum(1 for box in boxes if box.width / width > 0.95)
                row = {
                    "series": series.name,
                    "chapter": chapter.name,
                    "page": page.name,
                    "width": width,
                    "height": height,
                    "panels": len(boxes),
                    "zero": int(not boxes),
                    "mean_confidence": round(
                        sum(box.confidence for box in boxes) / len(boxes), 4) if boxes else 0,
                    "full_width_fraction": round(full_width / len(boxes), 3) if boxes else 0,
                    "max_panels": len(boxes),
                    "time_s": round(elapsed, 3),
                }
                rows.append(row)
                if overlays < 6:
                    preview = image.copy()
                    for box in boxes:
                        cv2.rectangle(
                            preview, (box.x, box.y),
                            (box.x + box.width, box.y + box.height),
                            (0, 255, 0), max(3, width // 250))
                    scale = min(1.0, 1200 / max(preview.shape[:2]))
                    if scale < 1:
                        preview = cv2.resize(preview, None, fx=scale, fy=scale)
                    safe = f"{series.name[:20]}_{chapter.name[:20]}_{page.name}".replace(" ", "_")
                    safe = "".join(ch for ch in safe if ch.isalnum() or ch in "._-")
                    cv2.imwrite(str(out / safe), preview)
                    overlays += 1
                print(f"  {series.name} / {chapter.name} / {page.name}: {len(boxes)} panels", flush=True)
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for series in sorted({row["series"] for row in rows}):
        subset = [row for row in rows if row["series"] == series]
        summary[series] = {
            "pages": len(subset),
            "panels": sum(row["panels"] for row in subset),
            "zero_pages": sum(row["zero"] for row in subset),
            "mean_panels": round(sum(row["panels"] for row in subset) / len(subset), 2),
            "mean_confidence": round(sum(row["mean_confidence"] for row in subset) / len(subset), 3),
            "mean_full_width_fraction": round(
                sum(row["full_width_fraction"] for row in subset) / len(subset), 3),
            "mean_time_s": round(sum(row["time_s"] for row in subset) / len(subset), 3),
        }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
