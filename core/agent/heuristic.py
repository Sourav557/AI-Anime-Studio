"""Deterministic frame-quality critic used when a vision model is unavailable."""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
from PIL import Image

from core.agent.critic import CriticResult


def _load(path: str) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0


def critique_heuristic(frame_paths: List[str],
                       context: Dict[str, Any]) -> CriticResult:
    arrays = [_load(path) for path in frame_paths]
    if not arrays:
        raise ValueError("No frames supplied to heuristic critic.")
    height = min(array.shape[0] for array in arrays)
    width = min(array.shape[1] for array in arrays)
    arrays = [array[:height, :width] for array in arrays]
    brightness = [float(frame.mean()) for frame in arrays]
    contrast = [float(frame.std()) for frame in arrays]
    colorfulness = [
        float(np.mean(np.std(frame, axis=(0, 1)))) for frame in arrays]
    dark = [float(np.mean(frame.max(axis=2) < 0.08)) for frame in arrays]
    blown = [float(np.mean(frame.min(axis=2) > 0.96)) for frame in arrays]
    motion = 0.0
    if len(arrays) > 1:
        motion = float(np.mean([
            np.mean(np.abs(arrays[index] - arrays[index - 1]))
            for index in range(1, len(arrays))]))
    mean_brightness = float(np.mean(brightness))
    mean_contrast = float(np.mean(contrast))
    mean_color = float(np.mean(colorfulness))
    mean_dark = float(np.mean(dark))
    mean_blown = float(np.mean(blown))

    issues = []
    suggestions = []
    if mean_dark > 0.45:
        issues.append({
            "severity": "error", "code": "near_black",
            "message": f"{mean_dark * 100:.0f}% of sampled frames are near-black."})
        suggestions.append("Remove the black/title-card opening or move it later.")
    if mean_blown > 0.35:
        issues.append({
            "severity": "warning", "code": "blown_highlights",
            "message": f"{mean_blown * 100:.0f}% of sampled pixels are blown out."})
    if mean_contrast < 0.06:
        issues.append({
            "severity": "warning", "code": "flat_contrast",
            "message": "Sampled frames have very low contrast."})
        suggestions.append("Increase contrast or use a stronger grade.")
    if len(arrays) > 1 and motion < 0.015:
        issues.append({
            "severity": "warning", "code": "static_frames",
            "message": "Sampled frames are nearly identical; the cut may feel static."})
        suggestions.append("Add motion, reaction coverage, or a tighter cut.")
    if mean_brightness < 0.10 or mean_brightness > 0.92:
        issues.append({
            "severity": "warning", "code": "exposure",
            "message": f"Average brightness is {mean_brightness * 100:.0f}%."})

    base = 6.5
    if mean_dark > 0.45:
        base -= 2.0
    if mean_contrast < 0.06:
        base -= 1.0
    if mean_blown > 0.35:
        base -= 0.7
    if len(arrays) > 1 and motion < 0.015:
        base -= 0.8
    score = max(0.0, min(10.0, base))
    verdict = "revise" if any(
        issue["severity"] == "error" for issue in issues) else "pass"
    return CriticResult(
        scores={
            "emotion": score,
            "story": score,
            "rhythm": score,
            "eye_trace": score,
            "screen_direction": score,
            "spatial": score,
        },
        verdict=verdict, issues=issues, suggestions=suggestions,
        raw="heuristic", backend="heuristic")
