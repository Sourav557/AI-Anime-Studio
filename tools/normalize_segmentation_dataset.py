"""Normalize external image/mask data for SegFormer training."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.segmentation_dataset import normalize_dataset


def parse_map(value: str):
    if not value:
        return None
    result = {}
    for pair in value.split(","):
        source, target = pair.split(":")
        result[int(source)] = int(target)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", required=True)
    parser.add_argument("--masks", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--class-map", default="", help="e.g. 0:0,255:1")
    parser.add_argument("--classes", default="background,panel")
    parser.add_argument("--license", default="See source dataset license")
    args = parser.parse_args()
    names = [name.strip() for name in args.classes.split(",") if name.strip()]
    manifest = normalize_dataset(
        args.images, args.masks, args.output,
        class_map=parse_map(args.class_map), class_names=names,
        license_note=args.license)
    print(manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
