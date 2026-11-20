"""Detect burned-in captions so narration captions do not stack on them."""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Any, Dict, List

import cv2
import numpy as np

from core.ffmpeg_utils import probe, run_ffmpeg


def _text_boxes(image_path: str) -> Dict[str, Any]:
    image = cv2.imread(image_path)
    if image is None:
        return {"boxes": 0, "density": 0.0, "confidence": 0.0}
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (640, int(640 * height / max(1, width))))
    height, width = gray.shape[:2]
    roi = gray[int(height * 0.50):, :]
    best_boxes = 0
    best_density = 0.0
    for polarity in (cv2.THRESH_BINARY, cv2.THRESH_BINARY_INV):
        _, binary = cv2.threshold(
            roi, 0, 255, polarity + cv2.THRESH_OTSU)
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
            binary, 8)
        boxes = 0
        for index in range(1, count):
            x, y, w, h, area = stats[index]
            if (3 <= w <= 80 and 7 <= h <= 55 and area >= 12
                    and 0.12 <= w / max(1, h) <= 8.0):
                boxes += 1
        density = float(np.count_nonzero(binary)) / max(1, binary.size)
        if boxes > best_boxes:
            best_boxes = boxes
            best_density = density
    boxes = best_boxes
    density = best_density
    confidence = min(1.0, boxes / 28.0 * 0.7 + density * 4.0 * 0.3)
    return {
        "boxes": boxes,
        "density": round(density, 4),
        "confidence": round(confidence, 3),
    }


def _sample_frames(source: str) -> List[str]:
    extension = os.path.splitext(source)[1].lower()
    if extension in (".png", ".jpg", ".jpeg", ".webp"):
        return [source]
    info = probe(source)
    duration = float(info.get("duration", 0.0) or 0.0)
    if duration <= 0:
        return []
    directory = tempfile.mkdtemp(prefix="source_text_")
    paths = []
    try:
        for index, fraction in enumerate((0.2, 0.5, 0.8)):
            path = os.path.join(directory, f"frame_{index}.png")
            run_ffmpeg([
                "-ss", f"{duration * fraction:.3f}", "-i", source,
                "-frames:v", "1", "-y", path])
            if os.path.exists(path):
                paths.append(path)
    finally:
        # Frames are returned, so cleanup happens after analysis.
        pass
    return paths


def _cleanup(paths: List[str]) -> None:
    if not paths:
        return
    directory = os.path.dirname(paths[0])
    if os.path.basename(directory).startswith("source_text_"):
        shutil.rmtree(directory, ignore_errors=True)


def detect_source_captions(source: str) -> Dict[str, Any]:
    """Return a conservative burned-in text verdict for a video or image."""
    frames = _sample_frames(source)
    try:
        results = [_text_boxes(path) for path in frames]
    finally:
        _cleanup(frames)
    if not results:
        return {"has_source_captions": False, "confidence": 0.0,
                "frames": 0, "boxes": 0}
    boxes = sum(result["boxes"] for result in results)
    confidence = max(result["confidence"] for result in results)
    has_text = boxes >= 14 and confidence >= 0.30
    return {
        "has_source_captions": bool(has_text),
        "confidence": round(confidence, 3),
        "frames": len(results),
        "boxes": boxes,
    }


def detect_project_captions(project) -> Dict[str, Any]:
    for source in getattr(project, "source_files", []):
        if source and os.path.exists(source):
            result = detect_source_captions(source)
            result["source"] = source
            return result
    return {"has_source_captions": False, "confidence": 0.0,
            "frames": 0, "boxes": 0}
