"""Product KPI computation from local telemetry counters."""
from __future__ import annotations


def _count(counters: dict, *names: str) -> int:
    return sum(int(counters.get(name, 0)) for name in names)


def compute_kpis(snapshot: dict) -> dict:
    counters = snapshot.get("counters", {}) if isinstance(snapshot, dict) else {}
    starts = int(counters.get("app_start", 0))
    crashes = int(counters.get("crash", 0))
    renders_started = _count(counters, "export_start", "render_start")
    renders_ok = _count(counters, "export_done", "render_done")
    renders_failed = _count(counters, "export_fail", "render_fail",
                            "render_failed")
    finished = renders_ok + renders_failed
    recoveries = int(counters.get("crash_recovered", 0))
    return {
        "app_starts": starts,
        "crashes": crashes,
        "crash_free_sessions": max(0, starts - crashes) if starts else 0,
        "crash_free_rate": (max(0, starts - crashes) / starts
                            if starts else None),
        "renders_started": renders_started,
        "renders_succeeded": renders_ok,
        "renders_failed": renders_failed,
        "render_success_rate": (renders_ok / finished if finished else None),
        "recoveries": recoveries,
        "events": len(snapshot.get("events", []))
        if isinstance(snapshot, dict) else 0,
    }


def format_kpis(kpis: dict) -> str:
    def pct(value):
        return "n/a" if value is None else f"{value * 100:.1f}%"
    return "\n".join([
        f"App starts:          {kpis['app_starts']}",
        f"Crashes:             {kpis['crashes']}",
        f"Crash-free sessions: {kpis['crash_free_sessions']}",
        f"Crash-free rate:     {pct(kpis['crash_free_rate'])}",
        f"Renders started:     {kpis['renders_started']}",
        f"Renders succeeded:   {kpis['renders_succeeded']}",
        f"Renders failed:      {kpis['renders_failed']}",
        f"Render success rate: {pct(kpis['render_success_rate'])}",
        f"Recoveries:          {kpis['recoveries']}",
    ])
