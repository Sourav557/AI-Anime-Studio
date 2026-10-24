"""Smoke-test OmniRoute without exposing the API key."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.ai.openai_provider import OpenAIProvider


def main() -> int:
    parser = argparse.ArgumentParser(description="List models and test an OmniRoute model")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OMNIROUTE_BASE_URL", "http://localhost:20128/v1"))
    parser.add_argument("--model", default="")
    args = parser.parse_args()
    try:
        provider = OpenAIProvider(model=args.model or "test", base_url=args.base_url)
        models = provider.client.models.list()
        ids = [model.id for model in models.data]
        print(f"OmniRoute OK: {len(ids)} models")
        for model_id in ids[:60]:
            print(" -", model_id)
        if args.model:
            print(f"\nTesting {args.model}...")
            print(provider.generate_text("Reply with exactly: OK"))
        else:
            print("\nPass --model <id> to run a generation test.")
    except Exception as exc:
        print(f"OmniRoute test failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
