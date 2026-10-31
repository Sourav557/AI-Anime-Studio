"""Convert COCO panel boxes into binary masks for segmentation training."""
import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np


def convert_split(coco_dir: Path, split: str, output: Path) -> int:
    payload = json.loads(
        (coco_dir / "annotations" / f"instances_{split}2017.json").read_text(encoding="utf-8"))
    images = {image["id"]: image for image in payload["images"]}
    boxes = {}
    for annotation in payload["annotations"]:
        bbox = annotation.get("bbox")
        if bbox and len(bbox) == 4:
            boxes.setdefault(annotation["image_id"], []).append(bbox)
    image_out = output / "images"
    mask_out = output / "masks"
    image_out.mkdir(parents=True, exist_ok=True)
    mask_out.mkdir(parents=True, exist_ok=True)
    rows = []
    for image_id, image in images.items():
        source = coco_dir / f"{split}2017" / image["file_name"]
        if not source.exists():
            continue
        frame = cv2.imread(str(source))
        if frame is None:
            continue
        mask = np.zeros(frame.shape[:2], dtype=np.uint8)
        for x, y, w, h in boxes.get(image_id, []):
            x1, y1 = max(0, int(x)), max(0, int(y))
            x2, y2 = min(frame.shape[1], int(x + w)), min(frame.shape[0], int(y + h))
            if x2 > x1 and y2 > y1:
                mask[y1:y2, x1:x2] = 255
        name = f"{image['file_name'].replace('/', '__')}"
        target_image = image_out / name
        if not target_image.exists():
            shutil.copy2(source, target_image)
        target_mask = mask_out / f"{Path(name).stem}.png"
        cv2.imwrite(str(target_mask), mask)
        rows.append(f"{target_image}\t{target_mask}")
    (output / f"{split}.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return len(rows)


def convert_comix_masks(coco_dir: str, output_dir: str) -> dict:
    root = Path(coco_dir)
    out = Path(output_dir)
    counts = {}
    for split in ("train", "val", "test"):
        path = root / "annotations" / f"instances_{split}2017.json"
        if path.exists():
            counts[split] = convert_split(root, split, out)
    (out / "dataset.json").write_text(json.dumps({
        "images": "images/",
        "masks": "masks/",
        "class_names": ["background", "panel"],
        "num_classes": 2,
        "license": "comix-v0.1 public-domain pages; boxes are model-generated",
        "count": sum(counts.values()),
    }, indent=2), encoding="utf-8")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coco", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(convert_comix_masks(args.coco, args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
