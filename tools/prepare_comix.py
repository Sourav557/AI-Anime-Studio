"""Convert comix-v0.1 WebDataset shards to COCO for YOLOX."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.comix import convert_comix


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tars", required=True, help="Directory containing pages-*.tar shards")
    parser.add_argument("--output", required=True, help="Output COCO/YOLOX dataset folder")
    parser.add_argument(
        "--source", default="fasterrcnn", choices=["fasterrcnn", "magi"],
        help="Detection source in each comix JSON")
    parser.add_argument("--min-panels", type=int, default=1)
    args = parser.parse_args()
    counts = convert_comix(args.tars, args.output, args.source, args.min_panels)
    print(f"Dataset written to {args.output}")
    print(f"train={counts.get('train', 0)} val={counts.get('val', 0)} test={counts.get('test', 0)}")
    print("These panel boxes are model-generated, not human ground truth.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
