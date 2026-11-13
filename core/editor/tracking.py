"""Template-based point tracking for overlay clips."""
from __future__ import annotations

from typing import Callable, List, Optional


def track_point(source: str, start_seconds: float, duration: float,
                point_x: float, point_y: float, sample_fps: int = 8,
                template_size: int = 64, search_radius: int = 48,
                on_progress: Optional[Callable[[float], None]] = None
                ) -> List[dict]:
    """Track a normalized point and return normalized deltas over time."""
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "Motion tracking requires OpenCV (opencv-python-headless).") from exc
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        raise RuntimeError(f"Could not open video: {source}")
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, start_seconds * 1000.0)
        ok, frame = capture.read()
        if not ok or frame is None:
            raise RuntimeError("Could not read the first tracking frame.")
        height, width = frame.shape[:2]
        center_x = int(max(0, min(width - 1, point_x * width)))
        center_y = int(max(0, min(height - 1, point_y * height)))
        size = max(16, min(template_size, width, height))
        half = size // 2
        left = max(0, min(width - size, center_x - half))
        top = max(0, min(height - size, center_y - half))
        template = cv2.cvtColor(
            frame[top:top + size, left:left + size], cv2.COLOR_BGR2GRAY)
        points = []
        samples = max(1, int(duration * sample_fps))
        for index in range(samples + 1):
            time_value = index / sample_fps
            capture.set(cv2.CAP_PROP_POS_MSEC,
                        (start_seconds + time_value) * 1000.0)
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            x0 = max(0, center_x - size // 2 - search_radius)
            y0 = max(0, center_y - size // 2 - search_radius)
            x1 = min(width, center_x + size // 2 + search_radius)
            y1 = min(height, center_y + size // 2 + search_radius)
            if x1 - x0 < size or y1 - y0 < size:
                break
            result = cv2.matchTemplate(
                gray[y0:y1, x0:x1], template, cv2.TM_CCOEFF_NORMED)
            _min_val, max_val, _min_loc, max_loc = cv2.minMaxLoc(result)
            if max_val < 0.2:
                break
            center_x = x0 + max_loc[0] + size // 2
            center_y = y0 + max_loc[1] + size // 2
            points.append({
                "time": time_value,
                "x": center_x / max(1, width),
                "y": center_y / max(1, height),
            })
            if on_progress:
                on_progress((index / max(1, samples)) * 100.0)
        return points
    finally:
        capture.release()
