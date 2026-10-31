"""Extract a CoMix page shard into panel masks for segmentation training."""
import argparse
import io
import json
import tarfile
import random
from pathlib import Path

import cv2
import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tar", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--limit", type=int, default=240)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    out = Path(args.output)
    image_dir = out / "images"
    mask_dir = out / "masks"
    image_dir.mkdir(parents=True, exist_ok=True)
    mask_dir.mkdir(parents=True, exist_ok=True)
    records = []
    with tarfile.open(args.tar) as archive:
        members = {member.name: member for member in archive.getmembers() if member.isfile()}
        stems = sorted(
            name[:-5] for name in members
            if name.endswith(".json") and name[:-5] + ".jpg" in members
            and name[:-5] + ".seg.npz" in members)
        random.Random(args.seed).shuffle(stems)
        for stem in stems[:args.limit]:
            image = cv2.imdecode(
                np.frombuffer(archive.extractfile(members[stem + ".jpg"]).read(), dtype=np.uint8),
                cv2.IMREAD_COLOR)
            if image is None:
                continue
            payload = np.load(io.BytesIO(
                archive.extractfile(members[stem + ".seg.npz"]).read()))
            mask = np.zeros(image.shape[:2], dtype=np.uint8)
            for key in payload.files:
                if key.startswith("panels_") and key.endswith("_mask"):
                    value = payload[key]
                    if value.shape == mask.shape:
                        mask[value.astype(bool)] = 255
            if not mask.any():
                continue
            name = stem.replace("/", "__")
            cv2.imwrite(str(image_dir / f"{name}.jpg"), image)
            cv2.imwrite(str(mask_dir / f"{name}.png"), mask)
            records.append((str(image_dir / f"{name}.jpg"), str(mask_dir / f"{name}.png")))
    # Page-level split for the smoke run; replace with a book-level split for production.
    random.Random(args.seed).shuffle(records)
    n_val = max(1, len(records) // 6)
    n_test = max(1, len(records) // 6)
    splits = {
        "train": records[:-(n_val + n_test)],
        "val": records[-(n_val + n_test):-n_test],
        "test": records[-n_test:],
    }
    for split, rows in splits.items():
        (out / f"{split}.txt").write_text(
            "\n".join(f"{image}\t{mask}" for image, mask in rows) + "\n",
            encoding="utf-8")
    (out / "dataset.json").write_text(json.dumps({
        "images": "images/",
        "masks": "masks/",
        "class_names": ["background", "panel"],
        "num_classes": 2,
        "license": "CoMix CC0; SAMv2 masks",
        "count": len(records),
        "splits": {key: len(value) for key, value in splits.items()},
    }, indent=2), encoding="utf-8")
    print({"count": len(records), **{key: len(value) for key, value in splits.items()}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
