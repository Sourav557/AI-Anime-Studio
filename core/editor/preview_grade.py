"""Program-monitor preview grade (numpy), mirroring export filters.

Export is exact ffmpeg (exposure/eq/colorbalance/hue/vibrance/
curves/vignette via core.render.long_video._effect_filters). This
module is the preview approximation, extracted from the timeline UI
so it can be fidelity-tested against real export frames
(tests/test_editor_color_curves.py::test_preview_matches_export).

Covered: exposure, brightness/contrast/gamma, saturation,
temperature/tint, highlights/shadows, hue shift + HSL saturation,
vibrance, color curves, vignette. Not covered (export-only, stated
in the inspector hint): LUT files.
"""
from __future__ import annotations


def _num(effects, key, default=0.0):
    try:
        value = effects.get(key, default)
        return float(default if value is None else value)
    except (TypeError, ValueError):
        return float(default)


def grade_is_identity(effects) -> bool:
    if not effects:
        return True
    if "color_enabled" in effects and not _num(effects, "color_enabled", 1):
        return True
    from core.editor.color_curves import normalize_curves
    if normalize_curves(effects.get("color_curves")):
        return False
    defaults = {"contrast": 1.0, "saturation": 1.0, "gamma": 1.0,
                "hsl_saturation": 1.0}
    for key in ("exposure", "brightness", "contrast", "saturation",
                "temperature", "tint", "highlights", "shadows",
                "vibrance", "hue", "hsl_saturation", "gamma",
                "vignette"):
        if abs(_num(effects, key, defaults.get(key, 0.0))
               - defaults.get(key, 0.0)) > 0.001:
            return False
    return True


def apply_preview_grade(array, effects):
    """Grade a float HxWx3 array in 0..1; returns a new array."""
    import numpy as np
    if grade_is_identity(effects):
        return array
    out = np.array(array, dtype=np.float32, copy=True)
    exposure = _num(effects, "exposure")
    if exposure:
        out = out * (2.0 ** exposure)
    brightness = _num(effects, "brightness")
    contrast = _num(effects, "contrast", 1.0)
    gamma = max(0.1, _num(effects, "gamma", 1.0))
    # ffmpeg eq: contrast/brightness around 0.5, gamma as pow(1/gamma)
    # on the normalized signal (eq gamma>1 brightens midtones).
    out = (out - 0.5) * contrast + 0.5 + brightness
    out = np.clip(out, 0.0, 1.0)
    if abs(gamma - 1.0) > 0.001:
        out = np.power(out, 1.0 / gamma)
    # Highlights/shadows: tonal-band lift/crush (colorbalance approx).
    shadows = _num(effects, "shadows")
    highlights = _num(effects, "highlights")
    if shadows or highlights:
        luma = out.mean(axis=2, keepdims=True)
        out = out + shadows * 0.18 * (1.0 - luma) ** 2 \
            + highlights * 0.18 * luma ** 2
        out = np.clip(out, 0.0, 1.0)
    saturation = _num(effects, "saturation", 1.0)
    vibrance = _num(effects, "vibrance")
    hsl_sat = _num(effects, "hsl_saturation", 1.0)
    hue = _num(effects, "hue")
    if hue or abs(hsl_sat - 1.0) > 0.001:
        out = _hue_shift(out, hue, hsl_sat)
    if abs(saturation - 1.0) > 0.001 or vibrance:
        grey = out.mean(axis=2, keepdims=True)
        # Vibrance protects already-saturated pixels: scale its
        # contribution down where saturation is already high.
        spread = out.max(axis=2, keepdims=True) \
            - out.min(axis=2, keepdims=True)
        factor = saturation + vibrance * (1.0 - np.clip(spread, 0, 1))
        out = grey + (out - grey) * factor
    temperature = _num(effects, "temperature")
    tint = _num(effects, "tint")
    if temperature or tint:
        out[:, :, 0] *= 1.0 + temperature * 0.12 - tint * 0.04
        out[:, :, 1] *= 1.0 + tint * 0.08
        out[:, :, 2] *= 1.0 - temperature * 0.12 - tint * 0.04
    from core.editor.color_curves import apply_curves_array
    out = apply_curves_array(np.clip(out, 0.0, 1.0),
                             effects.get("color_curves"))
    vignette = _num(effects, "vignette")
    if vignette:
        height, width = out.shape[:2]
        yy, xx = np.mgrid[0:height, 0:width]
        dist = (((xx - width / 2) / max(1, width / 2)) ** 2
                + ((yy - height / 2) / max(1, height / 2)) ** 2) / 2
        out = out * (1.0 - vignette * 0.55
                     * np.clip(dist - 0.35, 0, 1))[..., None]
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def _hue_shift(array, degrees, saturation_scale):
    """Hue rotation + HSL saturation via colorsys-vectorized HSV."""
    import numpy as np
    out = np.clip(array, 0.0, 1.0)
    mx = out.max(axis=2)
    mn = out.min(axis=2)
    diff = mx - mn
    r, g, b = out[:, :, 0], out[:, :, 1], out[:, :, 2]
    hue = np.zeros_like(mx)
    mask = diff > 1e-6
    idx = mask & (mx == r)
    hue[idx] = (60 * ((g - b) / np.where(diff == 0, 1, diff)) + 360)[idx] % 360
    idx = mask & (mx == g)
    hue[idx] = (60 * ((b - r) / np.where(diff == 0, 1, diff)) + 120)[idx]
    idx = mask & (mx == b)
    hue[idx] = (60 * ((r - g) / np.where(diff == 0, 1, diff)) + 240)[idx]
    sat = np.where(mx > 1e-6, diff / np.where(mx == 0, 1, mx), 0.0)
    hue = (hue + degrees) % 360
    sat = np.clip(sat * saturation_scale, 0.0, 1.0)
    c = mx * sat
    x = c * (1 - np.abs((hue / 60) % 2 - 1))
    m = mx - c
    sector = (hue // 60).astype(int) % 6
    rgb = np.zeros_like(out)
    table = [(c, x, 0), (x, c, 0), (0, c, x),
             (0, x, c), (x, 0, c), (c, 0, x)]
    for i, (rr, gg, bb) in enumerate(table):
        sel = sector == i
        rgb[sel, 0] = np.asarray(rr)[sel] if np.ndim(rr) else rr
        rgb[sel, 1] = np.asarray(gg)[sel] if np.ndim(gg) else gg
        rgb[sel, 2] = np.asarray(bb)[sel] if np.ndim(bb) else bb
    return (rgb + m[..., None]).astype(np.float32)
