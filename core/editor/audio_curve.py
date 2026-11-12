"""Audio volume curves for the Assemble editor."""
from __future__ import annotations

from typing import Dict, List


def volume_expression(keyframes: List[Dict[str, float]], duration: float,
                      fallback: float = 1.0) -> str:
    """Return an FFmpeg volume expression using `t` (seconds)."""
    points = sorted(
        (max(0.0, min(float(k.get("time", 0.0)), duration)),
         max(0.0, float(k.get("value", fallback))))
        for k in keyframes)
    if not points:
        return f"{fallback:.3f}"
    if len(points) == 1:
        return f"{points[0][1]:.3f}"

    # Piecewise linear interpolation. The final segment holds the last value.
    expression = f"{points[-1][1]:.3f}"
    for index in range(len(points) - 1, 0, -1):
        t0, v0 = points[index - 1]
        t1, v1 = points[index]
        if t1 <= t0:
            continue
        slope = (v1 - v0) / (t1 - t0)
        expression = (
            f"if(lt(t,{t1:.3f}),"
            f"{v0:.3f}+({slope:.6f})*(t-{t0:.3f}),{expression})")
    return expression
