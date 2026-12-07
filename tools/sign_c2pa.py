"""Sign a rendered video with a C2PA manifest."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.trust.c2pa_signing import C2paIdentity, sign_file


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    result = sign_file(
        args.source, args.destination,
        C2paIdentity(args.cert, args.key), args.title)
    print(json.dumps({
        "destination": result["destination"],
        "trusted": result["trusted"],
        "manifest_bytes": len(result["manifest"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
