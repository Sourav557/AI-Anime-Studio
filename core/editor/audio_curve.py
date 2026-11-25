"""Audio/opacity curves for the Assemble editor."""
from __future__ import annotations

from typing import Dict, List


def _curve_expression(keyframes: List[Dict[str, float]], duration: float,
                      fallback: float, variable: str,
                      minimum: float | None = 0.0) -> str:
    def value(raw):
        number = float(raw)
        return number if minimum is None else max(minimum, number)

    points = sorted(
        (max(0.0, min(float(k.get("time", 0.0)), duration)),
         value(k.get("value", fallback)))
        for k in keyframes)
    if not points:
        return f"{fallback:.3f}"
    if len(points) == 1:
        return f"{points[0][1]:.3f}"

    expression = f"{points[-1][1]:.3f}"
    for index in range(len(points) - 1, 0, -1):
        t0, v0 = points[index - 1]
        t1, v1 = points[index]
        if t1 <= t0:
            continue
        slope = (v1 - v0) / (t1 - t0)
        expression = (
            f"if(lt({variable},{t1:.3f}),"
            f"{v0:.3f}+({slope:.6f})*({variable}-{t0:.3f}),{expression})")
    return expression


def volume_expression(keyframes: List[Dict[str, float]], duration: float,
                      fallback: float = 1.0) -> str:
    """FFmpeg volume expression using `t` (seconds)."""
    return _curve_expression(keyframes, duration, fallback, "t")


def opacity_expression(keyframes: List[Dict[str, float]], duration: float,
                       fallback: float = 1.0) -> str:
    """FFmpeg geq alpha expression using `T` (seconds)."""
    return _curve_expression(keyframes, duration, fallback, "T")


def position_expression(keyframes: List[Dict[str, float]], duration: float,
                        fallback: float = 0.0) -> str:
    """FFmpeg overlay x/y expression using `t` (seconds)."""
    return _curve_expression(keyframes, duration, fallback, "t",
                             minimum=None)


def scale_expression(keyframes: List[Dict[str, float]], duration: float,
                     fps: int, fallback: float = 1.0) -> str:
    """FFmpeg zoompan zoom expression using `on` (output frame number)."""
    return _curve_expression(
        keyframes, duration, max(1.0, fallback), f"(on/{max(1, fps)})",
        minimum=1.0)


def frame_position_expression(keyframes: List[Dict[str, float]],
                              duration: float, fps: int,
                              fallback: float = 0.0) -> str:
    """Pan expression evaluated by output frame number inside zoompan."""
    return _curve_expression(
        keyframes, duration, fallback, f"(on/{max(1, fps)})",
        minimum=None)


def rotation_expression(keyframes: List[Dict[str, float]], duration: float,
                        fallback: float = 0.0) -> str:
    """Rotation angle in degrees using `t` (seconds)."""
    return _curve_expression(
        keyframes, duration, fallback, "t", minimum=None)
