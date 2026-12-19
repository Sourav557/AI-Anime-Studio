"""RGB color curves: storage, ffmpeg filter, preview application.

Curves live in ``clip.effects["color_curves"]`` (same precedent as
the string ``lut_path``): ``{"master": [[x, y], ...], "r": [...],
"g": [...], "b": [...]}`` with x/y in 0..1. Export renders them with
ffmpeg's ``curves`` filter; the program-monitor preview applies the
same point sets with numpy interpolation, so preview and export use
one definition (see tests/test_editor_color_curves.py fidelity check).
"""
from __future__ import annotations

import copy
from typing import Dict, List

CHANNELS = ("master", "r", "g", "b")
IDENTITY = [[0.0, 0.0], [1.0, 1.0]]

CURVE_PRESETS: Dict[str, Dict[str, List[List[float]]]] = {
    "identity": {},
    "s_curve": {"master": [[0.0, 0.0], [0.25, 0.18],
                           [0.75, 0.82], [1.0, 1.0]]},
    "lifted_blacks": {"master": [[0.0, 0.08], [0.5, 0.52],
                                 [1.0, 1.0]]},
    "faded": {"master": [[0.0, 0.12], [0.5, 0.5], [1.0, 0.88]]},
    "crushed": {"master": [[0.0, 0.0], [0.2, 0.05],
                           [0.8, 0.95], [1.0, 1.0]]},
}


def normalize_curves(raw) -> Dict[str, List[List[float]]]:
    """Clamp/sort/dedupe a raw curves dict; identity channels drop."""
    result: Dict[str, List[List[float]]] = {}
    if not isinstance(raw, dict):
        return result
    for channel in CHANNELS:
        points = raw.get(channel)
        if not isinstance(points, (list, tuple)):
            continue
        cleaned = []
        for point in points:
            try:
                x, y = float(point[0]), float(point[1])
            except (TypeError, ValueError, IndexError):
                continue
            cleaned.append([max(0.0, min(1.0, x)),
                            max(0.0, min(1.0, y))])
        cleaned.sort(key=lambda p: p[0])
        deduped = []
        for point in cleaned:
            if deduped and abs(point[0] - deduped[-1][0]) < 1e-4:
                deduped[-1] = point
            else:
                deduped.append(point)
        if len(deduped) < 2:
            continue
        if all(abs(x - y) < 1e-4 for x, y in deduped):
            continue  # identity: no filter needed
        result[channel] = [[round(x, 4), round(y, 4)]
                           for x, y in deduped]
    return result


def curves_filter(raw) -> str:
    """ffmpeg ``curves=...`` filter text, or "" for identity."""
    curves = normalize_curves(raw)
    if not curves:
        return ""
    parts = []
    for channel in CHANNELS:
        points = curves.get(channel)
        if not points:
            continue
        spec = " ".join(f"{x:.3f}/{y:.3f}" for x, y in points)
        parts.append(f"{channel}='{spec}'")
    return "curves=" + ":".join(parts)


def apply_curves_array(array, raw):
    """Apply curves to a float HxWx3 array in 0..1 (preview path).

    Channel curves first, then master, matching ffmpeg's order
    closely enough for the fidelity tolerance in tests.
    """
    curves = normalize_curves(raw)
    if not curves:
        return array
    import numpy as np
    out = np.array(array, dtype=np.float32, copy=True)
    for index, channel in enumerate(("r", "g", "b")):
        points = curves.get(channel)
        if points:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            out[:, :, index] = np.interp(out[:, :, index], xs, ys)
    points = curves.get("master")
    if points:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        out = np.interp(out, xs, ys).astype(np.float32)
    return out


def set_curve_preset(clip, preset_id: str) -> None:
    curves = copy.deepcopy(CURVE_PRESETS.get(preset_id, {}))
    if curves:
        clip.effects["color_curves"] = curves
        clip.effects["color_enabled"] = 1.0
    else:
        clip.effects.pop("color_curves", None)
    clip.inspector["curve_preset"] = preset_id
