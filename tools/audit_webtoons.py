"""Audit panel detection across a stratified webtoon page sample."""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.panels import get_panel_detector


def pick(items, count):
    if len(items) <= count:
        return list(items)
    return [items[round(i * (len(items) - 1) / max(1, count - 1))] for i in range(count)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--per-series", type=int, default=17)
    parser.add_argument("--no-text-filter", action="store_true")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    failures = output / "failures"
    failures.mkdir(exist_ok=True)
    detector = get_panel_detector({
        "panel_backend": "yolox",
        "panel_model_path": str(Path(args.model).resolve()),
        "panel_score_threshold": 0.3,
        "panel_tile_height": 1280,
        "panel_tile_overlap": 160,
        "panel_tile_aspect_ratio": 3.0,
        "panel_webtoon_splitter": True,
        "panel_webtoon_aspect_ratio": 3.0,
        "panel_page_splitter": True,
        "panel_drop_text_boxes": not args.no_text_filter,
    })
    rows = []
    for series in sorted(path for path in Path(args.root).iterdir() if path.is_dir()):
        chapters = sorted(path for path in series.iterdir() if path.is_dir())
        pages = []
        for chapter in pick(chapters, 5):
            chapter_pages = sorted(
                path for path in chapter.iterdir()
                if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png"))
            pages.extend(pick(chapter_pages, 4))
        for page in pages[:args.per_series]:
            image = cv2.imread(str(page))
            if image is None:
                continue
            started = time.time()
            boxes = detector.detect(str(page), min_height=20)
            elapsed = time.time() - started
            h, w = image.shape[:2]
            full_page = sum(
                1 for box in boxes
                if box.width / w > 0.95 and box.height / h > 0.9)
            rows.append({
                "series": series.name,
                "chapter": page.parent.name,
                "page": page.name,
                "width": w,
                "height": h,
                "panels": len(boxes),
                "zero": int(not boxes),
                "full_page": int(full_page > 0),
                "mean_confidence": round(
                    sum(box.confidence for box in boxes) / len(boxes), 3) if boxes else 0,
                "seconds": round(elapsed, 3),
            })
            if not boxes or full_page:
                preview = image.copy()
                for box in boxes:
                    cv2.rectangle(
                        preview, (box.x, box.y),
                        (box.x + box.width, box.y + box.height),
                        (0, 255, 0), max(3, w // 250))
                scale = min(1.0, 800 / max(preview.shape[:2]))
                if scale < 1:
                    preview = cv2.resize(preview, None, fx=scale, fy=scale)
                safe = f"{series.name[:18]}_{page.parent.name[:18]}_{page.name}".replace(" ", "_")
                safe = "".join(ch for ch in safe if ch.isalnum() or ch in "._-")
                cv2.imwrite(str(failures / safe), preview)
    with open(output / "audit.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    summaries = {}
    for series in sorted({row["series"] for row in rows}):
        subset = [row for row in rows if row["series"] == series]
        summaries[series] = {
            "pages": len(subset),
            "panels": sum(row["panels"] for row in subset),
            "zero_pages": sum(row["zero"] for row in subset),
            "full_page_pages": sum(row["full_page"] for row in subset),
            "mean_panels": round(sum(row["panels"] for row in subset) / len(subset), 2),
            "mean_seconds": round(sum(row["seconds"] for row in subset) / len(subset), 3),
        }
    print(summaries)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
