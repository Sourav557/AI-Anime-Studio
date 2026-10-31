"""Validate and split external image/mask datasets for panel segmentation."""
import json
import random
import re
from pathlib import Path
from typing import Dict, List, Sequence

import cv2


IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
MASK_EXT = (".png", ".jpg", ".jpeg", ".webp")


def discover_pairs(images_dir: str, masks_dir: str) -> List[Dict]:
    images = {
        path.stem: path for path in Path(images_dir).iterdir()
        if path.suffix.lower() in IMAGE_EXT
    }
    masks = {
        path.stem: path for path in Path(masks_dir).iterdir()
        if path.suffix.lower() in MASK_EXT
    }
    pairs = []
    for stem in sorted(set(images) & set(masks)):
        image = cv2.imread(str(images[stem]))
        mask = cv2.imread(str(masks[stem]), 0)
        if image is None or mask is None:
            continue
        if image.shape[:2] != mask.shape[:2]:
            raise ValueError(
                f"Image/mask size mismatch for {stem}: "
                f"{image.shape[:2]} vs {mask.shape[:2]}")
        pairs.append({
            "stem": stem,
            "image": str(images[stem]),
            "mask": str(masks[stem]),
            "width": int(mask.shape[1]),
            "height": int(mask.shape[0]),
        })
    if not pairs:
        raise ValueError("No matching image/mask pairs found.")
    return pairs


def write_manifest(
    pairs: Sequence[Dict],
    output_dir: str,
    group_regex: str = r"^(.*?)[_-]\d+$",
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, int]:
    """Write a series-grouped split manifest without copying large images."""
    groups: Dict[str, List[Dict]] = {}
    for pair in pairs:
        match = re.search(group_regex, pair["stem"])
        group = match.group(1) if match and match.groups() else pair["stem"]
        groups.setdefault(group, []).append(pair)
    names = sorted(groups)
    rng = random.Random(seed)
    rng.shuffle(names)
    test_count = max(1, round(len(names) * test_ratio)) if test_ratio else 0
    val_count = max(1, round(len(names) * val_ratio)) if val_ratio else 0
    if test_count + val_count >= len(names):
        val_count = max(0, len(names) - test_count - 1)
    split_names = {
        "test": set(names[:test_count]),
        "val": set(names[test_count:test_count + val_count]),
        "train": set(names[test_count + val_count:]),
    }
    manifest = {"splits": {}, "groups": groups}
    counts = {}
    for split, group_names in split_names.items():
        rows = []
        for group in group_names:
            rows.extend(groups[group])
        counts[split] = len(rows)
        manifest["splits"][split] = rows
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    for split, rows in manifest["splits"].items():
        (out / f"{split}.txt").write_text(
            "\n".join(f"{row['image']}\t{row['mask']}" for row in rows) + "\n",
            encoding="utf-8")
    counts["groups"] = len(names)
    return counts
