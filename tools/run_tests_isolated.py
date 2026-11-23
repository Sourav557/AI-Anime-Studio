"""Run every test file in a fresh process.

Some Qt tests leak application state across files. Running each file in its own
process is deterministic and mirrors the release gate's isolation.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
REPORT = ROOT / "dist" / "release" / "isolated_test_report.json"


def main() -> int:
    python = sys.executable
    files = sorted(TESTS.glob("test_*.py"))
    results = []
    failed = 0
    for path in files:
        command = [
            python, "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider", str(path),
        ]
        try:
            run = subprocess.run(
                command, cwd=ROOT, capture_output=True, text=True,
                timeout=300)
            ok = run.returncode == 0
            detail = (run.stdout + "\n" + run.stderr).strip()[-1200:]
        except subprocess.TimeoutExpired:
            ok = False
            detail = "TIMEOUT after 300s"
        results.append({
            "file": path.name,
            "status": "PASS" if ok else "FAIL",
            "detail": detail,
        })
        print(f"{'PASS' if ok else 'FAIL'} {path.name}", flush=True)
        if not ok:
            failed += 1
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "files": len(files),
        "passed": len(files) - failed,
        "failed": failed,
        "results": results,
    }
    REPORT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\n{payload['passed']}/{payload['files']} files passed")
    print(f"Report: {REPORT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
