"""Convert ComicScene154 panel boxes into a binary panel-mask dataset."""
import json
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np


def _boxes(page: dict) -> List[Tuple[int, int, int, int]]:
    result = []
    for panel in page.get("panels", []):
        raw = panel.get("bbox")
        if not raw:
            continue
        if isinstance(raw, (list, tuple)):
            values = [float(value) for value in raw]
        else:
            values = [float(value) for value in str(raw).replace(",", " ").split()]
        if len(values) != 4:
            continue
        x1, y1, x2, y2 = values
        x1, y1 = max(0, int(round(x1))), max(0, int(round(y1)))
        x2, y2 = int(round(x2)), int(round(y2))
        if x2 > x1 and y2 > y1:
            result.append((x1, y1, x2 - x1, y2 - y1))
    return result


def convert_comicscene(root: str, output_dir: str) -> Dict[str, int]:
    source_root = Path(root)
    data_root = source_root / "Data"
    if not data_root.is_dir():
        data_root = source_root
    out = Path(output_dir)
    image_out = out / "images"
    mask_out = out / "masks"
    image_out.mkdir(parents=True, exist_ok=True)
    mask_out.mkdir(parents=True, exist_ok=True)
    counts = {}
    rows = {"train": [], "val": [], "test": []}
    splits = {
        "train": {"Alley_Oop", "Champ"},
        "val": {"Treasure_Comics"},
        "test": {"Western_Love"},
    }
    for series_dir in sorted(path for path in data_root.iterdir() if path.is_dir()):
        annotation = series_dir / f"{series_dir.name}.json"
        image_dir = series_dir / "images"
        if not annotation.exists() or not image_dir.exists():
            continue
        payload = json.loads(annotation.read_text(encoding="utf-8"))
        for page in payload.get("pages", []):
            name = page.get("file_name")
            image_path = image_dir / name
            if not image_path.exists():
                continue
            image = cv2.imread(str(image_path))
            if image is None:
                continue
            boxes = _boxes(page)
            if not boxes:
                continue
            mask = np.zeros(image.shape[:2], dtype=np.uint8)
            for x, y, w, h in boxes:
                mask[y:y + h, x:x + w] = 255
            stem = f"{series_dir.name}__{Path(name).stem}"
            cv2.imwrite(str(image_out / f"{stem}.jpg"), image)
            cv2.imwrite(str(mask_out / f"{stem}.png"), mask)
            split = next(
                (name for name, groups in splits.items() if series_dir.name in groups),
                "train")
            counts[split] = counts.get(split, 0) + 1
            rows[split].append((image_out / f"{stem}.jpg", mask_out / f"{stem}.png"))
    for split, split_rows in rows.items():
        (out / f"{split}.txt").write_text(
            "\n".join(f"{image}\t{mask}" for image, mask in split_rows) + "\n",
            encoding="utf-8")
    (out / "dataset.json").write_text(json.dumps({
        "images": "images/",
        "masks": "masks/",
        "num_classes": 2,
        "class_names": ["background", "panel"],
        "license": "ComicScene154 public-domain comics; annotations by dataset authors",
        "count": sum(counts.values()),
        "splits": counts,
    }, indent=2), encoding="utf-8")
    return counts
