"""Normalize image/mask datasets into semantic segmentation training data."""
import json
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import cv2
import numpy as np

from core.perception.mask_dataset import discover_pairs


def normalize_mask(mask: np.ndarray, class_map: Optional[Dict[int, int]] = None) -> np.ndarray:
    """Map a binary/color mask to contiguous uint8 class ids."""
    if mask.ndim == 3:
        mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    mask = mask.astype(np.uint8)
    if class_map:
        result = np.zeros_like(mask, dtype=np.uint8)
        for source, target in class_map.items():
            result[mask == int(source)] = int(target)
        return result
    values = set(int(value) for value in np.unique(mask))
    if values <= {0, 255}:
        return (mask > 0).astype(np.uint8)
    return mask


def normalize_dataset(
    images_dir: str,
    masks_dir: str,
    output_dir: str,
    class_map: Optional[Dict[int, int]] = None,
    class_names: Sequence[str] = ("background", "panel"),
    license_note: str = "See source dataset license",
) -> Dict:
    pairs = discover_pairs(images_dir, masks_dir)
    out = Path(output_dir)
    image_out = out / "images"
    mask_out = out / "masks"
    image_out.mkdir(parents=True, exist_ok=True)
    mask_out.mkdir(parents=True, exist_ok=True)
    for pair in pairs:
        shutil.copy2(pair["image"], image_out / Path(pair["image"]).name)
        mask = cv2.imread(pair["mask"], 0)
        normalized = normalize_mask(mask, class_map)
        cv2.imwrite(str(mask_out / f"{pair['stem']}.png"), normalized)
    manifest = {
        "images": "images/",
        "masks": "masks/",
        "class_names": list(class_names),
        "num_classes": len(class_names),
        "license": license_note,
        "count": len(pairs),
    }
    (out / "dataset.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def read_manifest(dataset_dir: str) -> Dict:
    path = Path(dataset_dir) / "dataset.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing dataset.json in {dataset_dir}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_pairs(dataset_dir: str) -> List[Dict]:
    root = Path(dataset_dir)
    manifest = read_manifest(str(root))
    images = {path.stem: path for path in (root / manifest["images"]).iterdir()
              if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")}
    masks = {path.stem: path for path in (root / manifest["masks"]).iterdir()
             if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")}
    return [
        {"stem": stem, "image": str(images[stem]), "mask": str(masks[stem])}
        for stem in sorted(set(images) & set(masks))
    ]
