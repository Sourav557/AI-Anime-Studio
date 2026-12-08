"""Local, provider-free visual direction for the native editor.

Computes frame statistics and face-based reaction candidates. It is deliberately
simple and inspectable: no model, no network, no pretend story understanding.
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, asdict
from typing import Any, Dict, List

from core.ffmpeg_utils import run_ffmpeg


@dataclass
class FrameSignal:
    clip_id: int
    start: float
    duration: float
    brightness: float
    contrast: float
    saturation: float
    face_ratio: float
    faces: int
    edge_density: float
    visual_interest: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _face_boxes(image) -> List[tuple]:
    try:
        import cv2
    except ImportError:
        return []
    if hasattr(cv2, "CascadeClassifier"):
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        boxes = cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(32, 32))
        return [tuple(int(value) for value in box) for box in boxes]
    # Stripped OpenCV builds may omit the cascade. Use a conservative
    # skin-tone region as a face candidate instead of failing the planner.
    try:
        blue, green, red = cv2.split(image)
        mask = ((red > 95) & (green > 40) & (blue > 20)
                & (red > green) & (red > blue)).astype("uint8")
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)
        result = []
        for index in range(1, count):
            x, y, width, height, area = stats[index]
            if area < image.shape[0] * image.shape[1] * 0.01:
                continue
            if width < 32 or height < 32:
                continue
            result.append((int(x), int(y), int(width), int(height)))
        return result
    except Exception:
        return []


def analyze_image(path: str, clip_id: int = 0, start: float = 0.0,
                  duration: float = 0.0) -> FrameSignal | None:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    image = cv2.imread(path)
    if image is None:
        return None
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    faces = _face_boxes(image)
    face_area = max((box[2] * box[3] for box in faces), default=0)
    face_ratio = face_area / max(1.0, float(width * height))
    brightness = float(np.mean(gray)) / 255.0
    contrast = min(1.0, float(np.std(gray)) / 64.0)
    saturation = float(np.mean(hsv[:, :, 1])) / 255.0
    edges = cv2.Canny(gray, 80, 160)
    edge_density = min(1.0, float(np.mean(edges > 0)) * 8.0)
    interest = min(1.0, (
        face_ratio * 2.2
        + contrast * 0.28
        + brightness * 0.16
        + saturation * 0.12
        + edge_density * 0.12
    ))
    return FrameSignal(
        clip_id=int(clip_id), start=round(float(start), 3),
        duration=round(float(duration), 3),
        brightness=round(brightness, 3), contrast=round(contrast, 3),
        saturation=round(saturation, 3), face_ratio=round(face_ratio, 4),
        faces=len(faces), edge_density=round(edge_density, 3),
        visual_interest=round(interest, 3))


def _frame_from_clip(clip, directory: str) -> str:
    path = str(getattr(clip, "source_path", "") or "")
    if not path or not os.path.exists(path):
        return ""
    if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
        return path
    at = float(getattr(clip, "in_point", 0.0)) + min(
        0.6, max(0.0, float(getattr(clip, "duration", 0.0)) / 2.0))
    out = os.path.join(directory, f"frame_{getattr(clip, 'id', 0)}.jpg")
    try:
        run_ffmpeg(["-ss", f"{max(0.0, at):.3f}", "-i", path,
                    "-frames:v", "1", "-q:v", "3", "-y", out])
    except Exception:
        return ""
    return out if os.path.exists(out) and os.path.getsize(out) > 100 else ""


def analyze_timeline(timeline, max_clips: int = 12) -> List[FrameSignal]:
    clips = [clip for clip in timeline.clips
             if getattr(clip, "track", 0) == 0
             and getattr(clip, "role", "") == "video"]
    if not clips:
        return []
    if len(clips) > max_clips:
        step = max(1, len(clips) // max_clips)
        clips = clips[::step][:max_clips]
    directory = tempfile.mkdtemp(prefix="native_visual_")
    signals: List[FrameSignal] = []
    try:
        for clip in clips:
            frame = _frame_from_clip(clip, directory)
            if not frame:
                continue
            signal = analyze_image(
                frame, getattr(clip, "id", 0),
                getattr(clip, "start", 0.0),
                getattr(clip, "duration", 0.0))
            if signal is not None:
                signals.append(signal)
    finally:
        import shutil
        shutil.rmtree(directory, ignore_errors=True)
    return signals


def reaction_candidates(signals: List[FrameSignal], limit: int = 5) -> List[Dict[str, Any]]:
    ranked = sorted(
        (signal for signal in signals if signal.faces > 0),
        key=lambda signal: -(signal.face_ratio * 2.0
                             + signal.contrast * 0.3
                             + signal.visual_interest))
    return [signal.as_dict() for signal in ranked[:max(1, int(limit))]]


def visual_context(timeline) -> Dict[str, Any]:
    signals = analyze_timeline(timeline)
    return {
        "frames": [signal.as_dict() for signal in signals],
        "reaction_candidates": reaction_candidates(signals),
        "sampled": len(signals),
    }
