"""Bridge from the Python 3.12 app to the Python 3.11 studio model runtime."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
PYTHON = ROOT / ".python311" / "python.exe"
WORKER = ROOT / "tools" / "studio_analyze.py"


def available() -> bool:
    return PYTHON.exists() and WORKER.exists()


def run(mode: str, target: str, timeout: int = 90) -> Any:
    if not available():
        return None
    try:
        result = subprocess.run(
            [str(PYTHON), str(WORKER), mode, str(target)],
            cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            return None
        return json.loads(result.stdout)
    except Exception:
        return None
