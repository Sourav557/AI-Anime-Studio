"""Keyframe lane model: per-parameter rows for the selected clip.

The canvas already draws keyframe diamonds on clips and can retime
them by dragging; this module backs the dedicated lane under the
timeline where each animated parameter gets its own row (Premiere
effect-controls style, flattened). Pure logic: add / move / delete /
value / interpolate / prev-next navigation, all clamped to the clip.
"""
from __future__ import annotations

from typing import List, Optional

# (param, label, clip attribute, current-value attribute or None)
LANE_PARAMS = (
    ("opacity", "Opacity", "opacity_keyframes", "opacity"),
    ("scale", "Scale", "scale_keyframes", "scale"),
    ("rotation", "Rotation", "rotation_keyframes", "rotation"),
    ("position", "Position", "position_keyframes", None),
    ("volume", "Volume", "volume_keyframes", "volume"),
)
_ATTRS = {param: attr for param, _l, attr, _v in LANE_PARAMS}
_VALUE_ATTR = {param: value for param, _l, _a, value in LANE_PARAMS}


def _points(clip, param: str) -> list:
    return getattr(clip, _ATTRS[param])


def _sort(points: list) -> None:
    points.sort(key=lambda p: float(p.get("time", 0.0)))


def lane_rows(clip) -> List[dict]:
    """Rows for the lane UI: one per parameter, points time-sorted."""
    rows = []
    for param, label, attr, _value in LANE_PARAMS:
        points = sorted(
            (dict(p) for p in getattr(clip, attr)),
            key=lambda p: float(p.get("time", 0.0)))
        rows.append({"param": param, "label": label,
                     "attr": attr, "points": points})
    return rows


def interpolate(clip, param: str, local_time: float):
    """Linear value at clip-local time (position -> (x, y) tuple).

    Outside the keyframed range the nearest keyframe holds; with no
    keyframes the clip's current static value is returned.
    """
    points = sorted(_points(clip, param),
                    key=lambda p: float(p.get("time", 0.0)))
    if param == "position":
        if not points:
            return (float(clip.position_x), float(clip.position_y))
        keys = [(float(p.get("time", 0.0)),
                 float(p.get("x", clip.position_x)),
                 float(p.get("y", clip.position_y))) for p in points]
        if local_time <= keys[0][0]:
            return (keys[0][1], keys[0][2])
        if local_time >= keys[-1][0]:
            return (keys[-1][1], keys[-1][2])
        for (t0, x0, y0), (t1, x1, y1) in zip(keys, keys[1:]):
            if t0 <= local_time <= t1:
                f = 0.0 if t1 == t0 else (local_time - t0) / (t1 - t0)
                return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
    if not points:
        attr = _VALUE_ATTR[param]
        return float(getattr(clip, attr)) if attr else 0.0
    keys = [(float(p.get("time", 0.0)), float(p.get("value", 0.0)))
            for p in points]
    if local_time <= keys[0][0]:
        return keys[0][1]
    if local_time >= keys[-1][0]:
        return keys[-1][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= local_time <= t1:
            f = 0.0 if t1 == t0 else (local_time - t0) / (t1 - t0)
            return v0 + (v1 - v0) * f
    return keys[-1][1]


def add_keyframe(clip, param: str, local_time: float,
                 value=None) -> int:
    """Add (or replace within 30ms) a keyframe; returns its index.

    Default value is the interpolated value at that time, so adding
    a point never makes the animation jump.
    """
    points = _points(clip, param)
    local_time = max(0.0, min(float(local_time), float(clip.duration)))
    for index, point in enumerate(points):
        if abs(float(point.get("time", 0.0)) - local_time) <= 0.03:
            _set_point(clip, param, point, local_time, value)
            _sort(points)
            return points.index(point)
    point = {"time": round(local_time, 3)}
    _set_point(clip, param, point, local_time, value)
    points.append(point)
    _sort(points)
    return points.index(point)


def _set_point(clip, param, point, local_time, value) -> None:
    point["time"] = round(float(local_time), 3)
    if param == "position":
        x, y = value if value is not None else interpolate(
            clip, param, local_time)
        point["x"], point["y"] = float(x), float(y)
        point.pop("value", None)
    else:
        point["value"] = float(
            interpolate(clip, param, local_time)
            if value is None else value)


def move_keyframe(clip, param: str, index: int,
                  new_time: float) -> int:
    """Retime a keyframe (clamped to the clip); returns new index."""
    points = _points(clip, param)
    if not (0 <= index < len(points)):
        return index
    point = points[index]
    point["time"] = round(
        max(0.0, min(float(new_time), float(clip.duration))), 3)
    _sort(points)
    return points.index(point)


def delete_keyframe(clip, param: str, index: int) -> bool:
    points = _points(clip, param)
    if 0 <= index < len(points):
        points.pop(index)
        return True
    return False


def set_keyframe_value(clip, param: str, index: int, value) -> bool:
    points = _points(clip, param)
    if not (0 <= index < len(points)):
        return False
    _set_point(clip, param, points[index],
               float(points[index].get("time", 0.0)), value)
    return True


def adjacent_keyframe_time(clip, local_time: float,
                           direction: int) -> Optional[float]:
    """Next (+1) / previous (-1) keyframe time across all params."""
    times = sorted({
        round(float(p.get("time", 0.0)), 3)
        for _param, _l, attr, _v in LANE_PARAMS
        for p in getattr(clip, attr)})
    if direction > 0:
        later = [t for t in times if t > local_time + 0.001]
        return later[0] if later else None
    earlier = [t for t in times if t < local_time - 0.001]
    return earlier[-1] if earlier else None
