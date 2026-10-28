"""Sample webtoon pages and generate YOLOX panel candidates for review."""
import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.panels import YOLOXOnnxDetector


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value)
    return value.strip("_")[:80]


def choose_pages(chapter_dir: Path, count: int):
    pages = sorted(
        path for path in chapter_dir.iterdir()
        if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png")
    )
    if not pages:
        return []
    count = min(count, len(pages))
    if count == 1:
        return [pages[len(pages) // 2]]
    indexes = []
    for i in range(count):
        index = round((i + 1) * (len(pages) - 1) / (count + 1))
        if index not in indexes:
            indexes.append(index)
    return [pages[index] for index in indexes]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--pages-per-chapter", type=int, default=2)
    parser.add_argument("--chapters-per-series", type=int, default=0)
    parser.add_argument("--score-threshold", type=float, default=0.25)
    parser.add_argument("--tile-height", type=int, default=1280)
    parser.add_argument("--overlays", type=int, default=3)
    args = parser.parse_args()

    root = Path(args.root)
    output = Path(args.output)
    images_out = output / "images"
    overlays_out = output / "overlays"
    annotations_out = output / "annotations"
    for path in (images_out, overlays_out, annotations_out):
        path.mkdir(parents=True, exist_ok=True)

    detector = YOLOXOnnxDetector(
        args.model, score_threshold=args.score_threshold,
        tile_height=args.tile_height, tile_overlap=160, tile_aspect_ratio=3.0)
    payload = {
        "info": {"description": "Webtoon panel candidates; model-generated, needs review"},
        "licenses": [],
        "images": [],
        "annotations": [],
        "categories": [{"id": 1, "name": "panel", "supercategory": "panel"}],
    }
    rows = []
    image_id = 1
    annotation_id = 1
    overlay_count = 0
    series_dirs = [path for path in sorted(root.iterdir()) if path.is_dir()]
    for series_dir in series_dirs:
        chapters = [path for path in sorted(series_dir.iterdir()) if path.is_dir()]
        if args.chapters_per_series:
            chapters = chapters[:args.chapters_per_series]
        print(f"Series {series_dir.name}: {len(chapters)} chapters", flush=True)
        for chapter in chapters:
            for page in choose_pages(chapter, args.pages_per_chapter):
                image = cv2.imread(str(page))
                if image is None:
                    continue
                boxes = detector.detect(str(page), min_height=20)
                unique = f"{safe_name(series_dir.name)}__{safe_name(chapter.name)}__{page.name}"
                target = images_out / unique
                shutil.copy2(page, target)
                payload["images"].append({
                    "id": image_id,
                    "file_name": unique,
                    "width": int(image.shape[1]),
                    "height": int(image.shape[0]),
                    "series": series_dir.name,
                    "chapter": chapter.name,
                })
                for box in boxes:
                    payload["annotations"].append({
                        "id": annotation_id,
                        "image_id": image_id,
                        "category_id": 1,
                        "bbox": [box.x, box.y, box.width, box.height],
                        "area": box.width * box.height,
                        "iscrowd": 0,
                        "score": box.confidence,
                        "source": "yolox",
                    })
                    annotation_id += 1
                rows.append({
                    "image": unique,
                    "series": series_dir.name,
                    "chapter": chapter.name,
                    "width": image.shape[1],
                    "height": image.shape[0],
                    "panels": len(boxes),
                    "mean_confidence": round(
                        sum(box.confidence for box in boxes) / len(boxes), 4)
                    if boxes else 0,
                })
                if overlay_count < args.overlays * max(1, len(series_dirs)):
                    preview = image.copy()
                    for box in boxes:
                        cv2.rectangle(
                            preview, (box.x, box.y),
                            (box.x + box.width, box.y + box.height),
                            (0, 255, 0), max(2, image.shape[1] // 250))
                    scale = min(1.0, 900 / max(preview.shape[:2]))
                    if scale < 1:
                        preview = cv2.resize(preview, None, fx=scale, fy=scale)
                    cv2.imwrite(str(overlays_out / unique), preview)
                    overlay_count += 1
                image_id += 1
                print(f"  {unique}: {len(boxes)} panels", flush=True)

    (annotations_out / "instances_all.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")
    with open(output / "candidates.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys() if rows else [])
        writer.writeheader()
        writer.writerows(rows)
    (output / "README.txt").write_text(
        "MODEL-GENERATED CANDIDATES. Correct every box before fine-tuning.\n"
        "Import images and annotations/instances_all.json into Label Studio/CVAT.\n"
        "Do not train on this file unchanged.\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(rows)} pages, {len(payload['annotations'])} boxes to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
