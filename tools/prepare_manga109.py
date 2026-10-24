"""Create COCO panel annotations from native Manga109 XML files."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.manga109 import convert_manga109


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, help="Manga109 root with images/ and annotations/")
    parser.add_argument("--output", required=True, help="Output COCO JSON")
    args = parser.parse_args()
    stats = convert_manga109(args.root, args.output)
    print(f"Wrote {args.output}")
    print(f"books={stats['books']} pages={stats['pages']} panels={stats['panels']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
