"""Inspector tab logic: Video / Color / Speed / Audio (M2).

Pure, UI-free helpers shared by the inspector panel, the export render
path and tests. Storage contract:

* Color parameters live on ``clip.effects`` (existing keys brightness /
  contrast / saturation / temperature / gamma / vignette / fade_in /
  fade_out, plus tint / exposure / highlights / shadows / vibrance /
  hue / hsl_saturation / color_enabled) and are rendered by
  ``core.render.long_video._effect_filters`` (eq / colorbalance / hue /
  vibrance / vignette / fade).
* Section state (transform / compositing / animation enables, fit
  mode, animation preset, grade preset name) lives in
  ``clip.inspector``.
* Speed ramps live in ``clip.speed_segments``: a list of
  ``{"start", "end", "speed"}`` where start/end are fractions (0..1) of
  the clip's source span. ``clip.duration`` is always the output
  duration and ``clip.source_duration`` the source span, so
  ``duration == source_duration * sum(frac / speed)``.
* Audio parameters are explicit clip fields (audio_fade_in/out, pan,
  denoise, normalize_audio) rendered by :func:`audio_chain_filters`.

Animation presets are baked into the existing keyframe lists
(opacity / scale / position), which the export path already
interpolates linearly (zoompan / geq alpha / overlay expressions).
Applying a preset replaces those three keyframe lists.
"""
from __future__ import annotations

import copy
from typing import Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Color
# ---------------------------------------------------------------------------

COLOR_DEFAULTS: Dict[str, float] = {
    "brightness": 0.0,
    "contrast": 1.0,
    "saturation": 1.0,
    "temperature": 0.0,
    "tint": 0.0,
    "exposure": 0.0,
    "highlights": 0.0,
    "shadows": 0.0,
    "vibrance": 0.0,
    "hue": 0.0,
    "hsl_saturation": 1.0,
    "gamma": 1.0,
    "vignette": 0.0,
}

# Preset grades. The first entries reuse the M1 library effect grades
# (core.editor.library_presets EFFECT_PRESETS) so both surfaces agree;
# the rest are inspector-only starting points. Values are effects dicts.
GRADE_PRESETS: List[Tuple[str, str, Dict[str, float]]] = [
    ("none", "None", {}),
    ("color-pop", "Color Pop", {"saturation": 1.35, "contrast": 1.12}),
    ("warm", "Warm", {"temperature": 0.8, "saturation": 1.1}),
    ("cool", "Cool", {"temperature": -0.8, "saturation": 0.95}),
    ("bw", "B&W", {"saturation": 0.0, "contrast": 1.08}),
    ("vignette", "Vignette", {"vignette": 0.7}),
    ("cinematic", "Cinematic",
     {"contrast": 1.15, "saturation": 0.85, "temperature": -0.25,
      "shadows": -0.2, "highlights": -0.15, "vignette": 0.35}),
    ("vivid-anime", "Vivid Anime",
     {"saturation": 1.45, "vibrance": 0.35, "contrast": 1.08,
      "exposure": 0.08}),
    ("soft", "Soft",
     {"contrast": 0.92, "brightness": 0.04, "saturation": 0.9,
      "highlights": -0.2}),
    ("night", "Night",
     {"exposure": -0.35, "temperature": -0.55, "saturation": 0.85,
      "shadows": -0.3}),
]


def apply_grade(clip, preset_id: str) -> None:
    """Reset color keys to defaults, then apply the named grade."""
    for key, value in COLOR_DEFAULTS.items():
        clip.effects[key] = value
    for pid, _name, values in GRADE_PRESETS:
        if pid == preset_id:
            clip.effects.update(values)
            break
    # A grade preset is a full starting point: curves reset with it
    # (re-apply a curve preset afterwards if wanted).
    clip.effects.pop("color_curves", None)
    clip.inspector.pop("curve_preset", None)
    clip.effects["color_enabled"] = 1.0
    clip.inspector["color_preset"] = preset_id


def reset_color(clip) -> None:
    apply_grade(clip, "none")


# ---------------------------------------------------------------------------
# Animation presets (baked to keyframes)
# ---------------------------------------------------------------------------

ANIMATION_PRESETS: List[Tuple[str, str]] = [
    ("none", "None"),
    ("fade_in", "Fade In"),
    ("fade_out", "Fade Out"),
    ("fade_in_out", "Fade In+Out"),
    ("slide_in", "Slide In"),
    ("zoom_in", "Zoom In"),
    ("zoom_out", "Zoom Out"),
    ("ken_burns", "Ken Burns"),
]
ANIMATION_DIRECTIONS = ("left", "right", "up", "down")


def apply_animation(clip, preset: str, direction: str = "left",
                    duration: float = 0.6) -> None:
    """Bake an animation preset into opacity/scale/position keyframes.

    Replaces those three keyframe lists. ``duration`` is the in/out
    ramp length for fade/slide/zoom; Ken Burns spans the whole clip.
    """
    total = max(0.1, float(clip.duration))
    ramp = max(0.1, min(float(duration or 0.6), total))
    opacity = max(0.0, min(1.0, float(clip.opacity)))
    clip.opacity_keyframes = []
    clip.scale_keyframes = []
    clip.position_keyframes = []
    if preset == "fade_in":
        clip.opacity_keyframes = [
            {"time": 0.0, "value": 0.0},
            {"time": ramp, "value": opacity}]
    elif preset == "fade_out":
        clip.opacity_keyframes = [
            {"time": max(0.0, total - ramp), "value": opacity},
            {"time": total, "value": 0.0}]
    elif preset == "fade_in_out":
        clip.opacity_keyframes = [
            {"time": 0.0, "value": 0.0},
            {"time": ramp, "value": opacity},
            {"time": max(ramp, total - ramp), "value": opacity},
            {"time": total, "value": 0.0}]
    elif preset == "slide_in":
        offset = 260.0
        dx, dy = {
            "left": (-offset, 0.0), "right": (offset, 0.0),
            "up": (0.0, -offset), "down": (0.0, offset),
        }.get(direction, (-offset, 0.0))
        clip.position_keyframes = [
            {"time": 0.0, "x": clip.position_x + dx,
             "y": clip.position_y + dy},
            {"time": ramp, "x": clip.position_x, "y": clip.position_y}]
        # A constant scale list routes the base-track render through
        # zoompan, which is what evaluates position expressions there.
        base = max(1.0, float(clip.scale))
        clip.scale_keyframes = [
            {"time": 0.0, "value": base},
            {"time": ramp, "value": base}]
    elif preset in ("zoom_in", "zoom_out"):
        low, high = 1.0, 1.28
        start, end = (low, high) if preset == "zoom_in" else (high, low)
        clip.scale_keyframes = [
            {"time": 0.0, "value": start},
            {"time": ramp, "value": end}]
    elif preset == "ken_burns":
        drift = 60.0
        dx, dy = {
            "left": (-drift, 0.0), "right": (drift, 0.0),
            "up": (0.0, -drift), "down": (0.0, drift),
        }.get(direction, (drift, 0.0))
        clip.scale_keyframes = [
            {"time": 0.0, "value": 1.06},
            {"time": total, "value": 1.26}]
        clip.position_keyframes = [
            {"time": 0.0, "x": clip.position_x, "y": clip.position_y},
            {"time": total, "x": clip.position_x + dx,
             "y": clip.position_y + dy}]
    clip.inspector["animation_preset"] = preset
    clip.inspector["animation_direction"] = direction
    clip.inspector["animation_duration"] = ramp
    clip.inspector["animation_enabled"] = preset != "none"


# ---------------------------------------------------------------------------
# Keyframes
# ---------------------------------------------------------------------------

KEYFRAME_ATTRS = {
    "scale": "scale_keyframes",
    "opacity": "opacity_keyframes",
    "rotation": "rotation_keyframes",
    "volume": "volume_keyframes",
    "position": "position_keyframes",
}


def keyframe_at(clip, param: str, local_time: float,
                tolerance: float = 0.06) -> Optional[dict]:
    attr = KEYFRAME_ATTRS[param]
    for point in getattr(clip, attr):
        if abs(float(point.get("time", 0.0)) - local_time) <= tolerance:
            return point
    return None


def toggle_keyframe(clip, param: str, local_time: float,
                    value: Optional[float] = None) -> bool:
    """Toggle a keyframe at clip-local ``local_time``.

    Returns True when a keyframe was added, False when removed.
    Position keyframes store {time, x, y} from the clip transform;
    other params store {time, value}.
    """
    attr = KEYFRAME_ATTRS[param]
    points = getattr(clip, attr)
    local_time = max(0.0, min(float(local_time), float(clip.duration)))
    existing = keyframe_at(clip, param, local_time)
    if existing is not None:
        points.remove(existing)
        return False
    if param == "position":
        points.append({"time": round(local_time, 3),
                       "x": float(clip.position_x),
                       "y": float(clip.position_y)})
    else:
        if value is None:
            value = float(getattr(clip, param))
        points.append({"time": round(local_time, 3),
                       "value": float(value)})
    points.sort(key=lambda point: float(point.get("time", 0.0)))
    return True


# ---------------------------------------------------------------------------
# Speed: uniform + ramping presets as segments
# ---------------------------------------------------------------------------

SPEED_MIN, SPEED_MAX = 0.1, 4.0

# (id, name, [(start_frac, end_frac, speed), ...])
SPEED_RAMP_PRESETS: List[Tuple[str, str, List[Tuple[float, float, float]]]] = [
    ("montage", "Montage",
     [(0.0, 0.25, 2.5), (0.25, 0.5, 0.6), (0.5, 0.75, 2.5),
      (0.75, 1.0, 1.0)]),
    ("bullet-time", "Bullet Time",
     [(0.0, 0.35, 1.6), (0.35, 0.65, 0.25), (0.65, 1.0, 1.6)]),
    ("hero-moment", "Hero Moment",
     [(0.0, 0.3, 1.0), (0.3, 0.7, 0.4), (0.7, 1.0, 1.2)]),
    ("slow-mo-reveal", "Slow-Mo Reveal",
     [(0.0, 0.4, 0.35), (0.4, 0.7, 0.6), (0.7, 1.0, 1.0)]),
]


def clamp_speed(speed: float) -> float:
    return max(SPEED_MIN, min(SPEED_MAX, float(speed)))


def segments_valid(segments: Sequence[dict]) -> bool:
    """Segments must tile [0, 1] contiguously with in-range speeds."""
    if not segments:
        return False
    cursor = 0.0
    for segment in segments:
        start = float(segment.get("start", -1.0))
        end = float(segment.get("end", -1.0))
        speed = float(segment.get("speed", 0.0))
        if abs(start - cursor) > 1e-6 or end <= start or end > 1.0 + 1e-6:
            return False
        if not (SPEED_MIN - 1e-9 <= speed <= SPEED_MAX + 1e-9):
            return False
        cursor = end
    return abs(cursor - 1.0) <= 1e-6


def segment_output_factor(segments: Sequence[dict]) -> float:
    """Output duration per unit of source span for these segments."""
    return sum((float(s["end"]) - float(s["start"])) / float(s["speed"])
               for s in segments)


def source_span(clip) -> float:
    """Source-media seconds the clip consumes, whatever its speed mode."""
    if getattr(clip, "source_duration", None):
        return float(clip.source_duration)
    segments = getattr(clip, "speed_segments", None) or []
    if segments_valid(segments):
        return float(clip.duration) / segment_output_factor(segments)
    return float(clip.duration) * clamp_speed(clip.speed)


def apply_uniform_speed(clip, speed: float) -> None:
    """Set uniform speed; duration follows, source span is preserved.

    Linked narration/caption clips are NOT retimed (they are separate
    timeline clips); the UI states this next to the control.
    """
    span = source_span(clip)
    speed = clamp_speed(speed)
    clip.speed_segments = []
    clip.speed = speed
    clip.source_duration = span
    clip.duration = max(0.05, span / speed)
    clip.inspector["speed_preset"] = "uniform"


def apply_speed_preset(clip, preset_id: str) -> bool:
    for pid, _name, raw in SPEED_RAMP_PRESETS:
        if pid != preset_id:
            continue
        span = source_span(clip)
        segments = [{"start": start, "end": end, "speed": speed}
                    for start, end, speed in raw]
        clip.speed_segments = segments
        clip.source_duration = span
        clip.duration = max(
            0.05, span * segment_output_factor(segments))
        # Legacy average speed for code that only reads clip.speed.
        clip.speed = clamp_speed(span / clip.duration)
        clip.inspector["speed_preset"] = preset_id
        return True
    return False


def atempo_chain(speed: float) -> List[str]:
    """atempo filters for a speed; atempo only accepts 0.5..2.0 each."""
    speed = clamp_speed(speed)
    if abs(speed - 1.0) < 0.001:
        return []
    factors = []
    remaining = speed
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return [f"atempo={factor:.4f}" for factor in factors]


# ---------------------------------------------------------------------------
# Audio chain
# ---------------------------------------------------------------------------

def audio_chain_filters(clip, duration: float) -> List[str]:
    """Per-clip audio filters (excluding trim/delay/volume gain).

    Order matters: denoise/normalize work on the retimed signal,
    fades use clip-local output time (applied before adelay in the
    render graph), pan last. Uniform speed atempo is included here;
    speed *segments* need a split/concat graph instead — see
    :func:`audio_segment_filters`.
    """
    filters: List[str] = []
    if not (getattr(clip, "speed_segments", None)
            and segments_valid(clip.speed_segments)):
        filters.extend(atempo_chain(float(getattr(clip, "speed", 1.0))))
    if getattr(clip, "denoise", False):
        # Same afftdn setting as core.audio.finish denoise.
        filters.append("afftdn=nf=-25")
    if getattr(clip, "normalize_audio", False):
        filters.append("dynaudnorm=p=0.9:m=10:g=15")
    duration = max(0.05, float(duration))
    fade_in = max(0.0, min(float(getattr(clip, "audio_fade_in", 0.0) or 0.0),
                           duration))
    fade_out = max(0.0, min(
        float(getattr(clip, "audio_fade_out", 0.0) or 0.0), duration))
    if fade_in > 0.01:
        filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
    if fade_out > 0.01:
        filters.append(
            f"afade=t=out:st={max(0.0, duration - fade_out):.3f}"
            f":d={fade_out:.3f}")
    pan = max(-1.0, min(1.0, float(getattr(clip, "pan", 0.0) or 0.0)))
    if abs(pan) > 0.01:
        left = 1.0 - max(0.0, pan)
        right = 1.0 + min(0.0, pan)
        filters.append(
            "aformat=channel_layouts=stereo,"
            f"pan=stereo|c0={left:.3f}*c0|c1={right:.3f}*c1")
    return filters


def audio_segment_filters(clip, in_label: str, out_label: str,
                          prefix: str) -> List[str]:
    """Split/trim/atempo/concat graph honoring speed segments.

    ``in_label`` is the raw input stream (e.g. ``2:a``); the result is
    ``out_label`` with clip-local timing starting at 0. Source times
    are absolute (in_point based) because the input is untrimmed.
    """
    segments = clip.speed_segments
    span = source_span(clip)
    count = len(segments)
    filters = [f"[{in_label}]asplit={count}"
               + "".join(f"[{prefix}s{i}]" for i in range(count))]
    labels = []
    for index, segment in enumerate(segments):
        start = float(clip.in_point) + float(segment["start"]) * span
        end = float(clip.in_point) + float(segment["end"]) * span
        chain = [f"atrim=start={start:.3f}:end={end:.3f}",
                 "asetpts=PTS-STARTPTS"]
        chain.extend(atempo_chain(float(segment["speed"])))
        label = f"{prefix}r{index}"
        filters.append(f"[{prefix}s{index}]" + ",".join(chain)
                       + f"[{label}]")
        labels.append(label)
    filters.append(
        "".join(f"[{label}]" for label in labels)
        + f"concat=n={count}:v=0:a=1[{out_label}]")
    return filters


def inspector_state(clip) -> Dict[str, object]:
    """Section state with defaults, for UI + render checks."""
    state = {
        "transform_enabled": True,
        "compositing_enabled": True,
        "animation_enabled": False,
        "fit_mode": "fit",
        "animation_preset": "none",
        "animation_direction": "left",
        "animation_duration": 0.6,
        "color_preset": "none",
        "speed_preset": "uniform",
    }
    state.update(copy.deepcopy(getattr(clip, "inspector", {}) or {}))
    return state
