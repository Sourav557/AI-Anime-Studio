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
    parser.add_argument("--ca", default="",
                        help="Path to the coordinator's cert.pem for TLS")
    parser.add_argument("--upload", action="store_true",
                        help="Upload rendered output to the coordinator")
    args = parser.parse_args()
    worker = RemoteRenderWorker(
        args.coordinator, args.token, poll_seconds=args.poll,
        ca_file=args.ca, upload=args.upload)
    worker.run_forever()


if __name__ == "__main__":
    sys.exit(main())
