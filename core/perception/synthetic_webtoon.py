"""Generate labelled tall webtoon strips from public-domain panel images."""
import json
import os
import random
from pathlib import Path
from typing import Dict, List, Sequence

import cv2
import numpy as np


def build_strip(
    panel_paths: Sequence[str],
    image_path: str,
    mask_path: str,
    width: int = 800,
    margin: int = 28,
    gutter: int = 24,
    seed: int = 0,
) -> Dict:
    """Compose panels vertically and return image/mask metadata with exact boxes."""
    if not panel_paths:
        raise ValueError("At least one panel image is required.")
    rng = random.Random(seed)
    loaded = []
    for path in panel_paths:
        image = cv2.imread(path)
        if image is None:
            raise ValueError(f"Failed to read panel: {path}")
        loaded.append(image)
    content_width = max(1, width - 2 * margin)
    scaled = []
    for image in loaded:
        height = int(image.shape[0] * content_width / image.shape[1])
        height = max(80, min(height, int(content_width * 1.5)))
        scaled.append(cv2.resize(image, (content_width, height), interpolation=cv2.INTER_AREA))
    height = margin * 2 + sum(item.shape[0] for item in scaled) + gutter * (len(scaled) - 1)
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    mask = np.zeros((height, width), dtype=np.uint8)
    boxes = []
    y = margin
    for image in scaled:
        h, w = image.shape[:2]
        canvas[y:y + h, margin:margin + w] = image
        mask[y:y + h, margin:margin + w] = 255
        boxes.append([margin, y, w, h])
        y += h + gutter
    os.makedirs(os.path.dirname(image_path) or ".", exist_ok=True)
    os.makedirs(os.path.dirname(mask_path) or ".", exist_ok=True)
    cv2.imwrite(image_path, canvas)
    cv2.imwrite(mask_path, mask)
    return {"width": width, "height": height, "boxes": boxes}


def generate_dataset(
    panel_paths: Sequence[str],
    output_dir: str,
    count: int = 20,
    width: int = 800,
    seed: int = 42,
) -> Dict:
    """Create image/mask pairs, COCO annotations, and a series-grouped split."""
    if not panel_paths:
        raise ValueError("No panel images supplied.")
    out = Path(output_dir)
    images_dir = out / "images"
    masks_dir = out / "masks"
    images_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    payload = {
        "info": {"description": "Synthetic webtoon panel segmentation"},
        "licenses": [],
        "images": [],
        "annotations": [],
        "categories": [{"id": 1, "name": "panel", "supercategory": "panel"}],
    }
    annotation_id = 1
    for index in range(count):
        chosen = [rng.choice(panel_paths) for _ in range(rng.randint(2, 5))]
        image_name = f"strip_{index:04d}.png"
        mask_name = f"strip_{index:04d}.png"
        meta = build_strip(
            chosen,
            str(images_dir / image_name),
            str(masks_dir / mask_name),
            width=width,
            seed=seed + index,
        )
        image_id = index + 1
        payload["images"].append({
            "id": image_id,
            "file_name": image_name,
            "mask_file": mask_name,
            "width": meta["width"],
            "height": meta["height"],
            "split": "val" if index % 10 == 8 else ("test" if index % 10 == 9 else "train"),
        })
        for x, y, w, h in meta["boxes"]:
            polygon = [[x, y, x + w, y, x + w, y + h, x, y + h]]
            payload["annotations"].append({
                "id": annotation_id,
                "image_id": image_id,
                "category_id": 1,
                "bbox": [x, y, w, h],
                "segmentation": polygon,
                "area": w * h,
                "iscrowd": 0,
            })
            annotation_id += 1
    (out / "annotations.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")
    manifest = {
        "count": count,
        "width": width,
        "license": "Generated from public-domain panel images",
        "images": "images/",
        "masks": "masks/",
        "annotations": "annotations.json",
    }
    (out / "dataset.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
