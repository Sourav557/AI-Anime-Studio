"""Prepare an external image/mask segmentation dataset (CoMix, SAM, etc.)."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.mask_dataset import discover_pairs, write_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", required=True)
    parser.add_argument("--masks", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--group-regex", default=r"^(.*?)[_-]\d+$")
    parser.add_argument("--val", type=float, default=0.15)
    parser.add_argument("--test", type=float, default=0.15)
    args = parser.parse_args()
    pairs = discover_pairs(args.images, args.masks)
    counts = write_manifest(
        pairs, args.output, group_regex=args.group_regex,
        val_ratio=args.val, test_ratio=args.test)
    print(f"pairs={len(pairs)} {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
