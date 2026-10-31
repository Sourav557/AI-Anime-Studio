"""Convert ComicScene154 into a binary panel-mask dataset."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.perception.comicscene import convert_comicscene


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    counts = convert_comicscene(args.root, args.output)
    print(f"dataset={args.output} {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
