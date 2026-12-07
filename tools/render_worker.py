"""Run a remote render worker against a coordinator."""
from __future__ import annotations

import argparse
import sys

from core.render.distributed import RemoteRenderWorker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--coordinator", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--poll", type=float, default=0.5)
    args = parser.parse_args()
    worker = RemoteRenderWorker(
        args.coordinator, args.token, poll_seconds=args.poll)
    worker.run_forever()


if __name__ == "__main__":
    sys.exit(main())
