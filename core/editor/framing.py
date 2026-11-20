"""Content-aware panel framing for comic/image clips."""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Optional, Tuple

import cv2
import numpy as np

from core.ffmpeg_utils import run_ffmpeg


def content_box(path: str, frame_time: float = 0.0) -> Optional[Tuple[float, ...]]:
    """Return a normalized (x, y, w, h) content box, or None."""
    temp_dir = None
    image_path = path
    try:
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            temp_dir = tempfile.mkdtemp(prefix="panel_crop_")
            image_path = os.path.join(temp_dir, "frame.png")
            run_ffmpeg([
                "-ss", f"{max(0.0, frame_time):.3f}", "-i", path,
                "-frames:v", "1", "-y", image_path])
        image = cv2.imread(image_path)
        if image is None:
            return None
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape[:2]
        border = max(2, min(height, width) // 40)
        samples = np.concatenate([
            gray[:border, :].reshape(-1),
            gray[-border:, :].reshape(-1),
            gray[:, :border].reshape(-1),
            gray[:, -border:].reshape(-1),
        ])
        background = float(np.median(samples))
        difference = cv2.absdiff(
            gray, np.full_like(gray, int(background)))
        mask = (difference > 24).astype(np.uint8) * 255
        mask = cv2.morphologyEx(
            mask, cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        x, y, w, h = cv2.boundingRect(max(contours, key=cv2.contourArea))
        if w < width * 0.12 or h < height * 0.12:
            return None
        if w * h < width * height * 0.06:
            return None
        return (
            round(x / width, 4), round(y / height, 4),
            round(w / width, 4), round(h / height, 4))
    except Exception:
        return None
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
