"""Print local KPI counters; no network access."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import telemetry
from core.kpi import compute_kpis, format_kpis


def main() -> int:
    snapshot = telemetry.snapshot()
    if not snapshot.get("enabled") and not snapshot.get("counters"):
        print("Telemetry is disabled or has no counters.")
        print(json.dumps(compute_kpis(snapshot), indent=2))
        return 0
    print(format_kpis(compute_kpis(snapshot)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
