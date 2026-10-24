"""Convert COCO panel annotations to YOLO labels for YOLOX."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.panel_dataset import convert_coco


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", required=True, help="Directory containing page images")
    parser.add_argument("--coco", required=True, help="COCO JSON annotation file")
    parser.add_argument("--output", required=True, help="Dataset output directory")
    parser.add_argument("--categories", default="", help="Comma-separated category names")
    parser.add_argument(
        "--group-regex", default="",
        help="Regex with one capture group for volume/book grouping, e.g. '^(vol\\d+)'")
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-copy-images", action="store_true")
    parser.add_argument(
        "--format", choices=["yolo", "coco"], default="yolo",
        help="yolo for generic inspection; coco for YOLOX training")
    args = parser.parse_args()
    categories = [item.strip() for item in args.categories.split(",") if item.strip()]
    counts = convert_coco(
        args.images,
        args.coco,
        args.output,
        category_names=categories or None,
        group_regex=args.group_regex or None,
        val_ratio=args.val_ratio,
        test_ratio=args.test_ratio,
        seed=args.seed,
        copy_images=not args.no_copy_images,
        format=args.format,
    )
    if args.format == "coco":
        print(f"COCO dataset written to {args.output}")
        print("For YOLOX, upload this folder and use annotations/instances_*.json.")
    else:
        print(f"Dataset written to {args.output}")
    print(f"train={counts['train']} val={counts['val']} test={counts['test']}")
    if args.format == "coco":
        print("Review the COCO annotations before uploading to Kaggle.")
    else:
        print("Review dataset.yaml and labels before training.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
