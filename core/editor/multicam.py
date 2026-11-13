"""Audio cross-correlation used to align multicam angles."""
from __future__ import annotations

import shutil
import subprocess
from typing import List

import numpy as np


def extract_pcm(path: str, start: float, duration: float,
                sample_rate: int = 8000) -> np.ndarray:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg executable not found in PATH.")
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.2, duration):.3f}",
        "-i", path, "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "s16le", "-",
    ]
    process = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if process.returncode != 0:
        raise RuntimeError(
            process.stderr.decode("utf-8", "replace").strip()
            or f"ffmpeg exited {process.returncode}")
    return np.frombuffer(process.stdout, dtype=np.int16).astype(np.float32)


def find_offset(reference: np.ndarray, candidate: np.ndarray,
                sample_rate: int = 8000,
                max_seconds: float = 5.0) -> float:
    """Return seconds to advance the candidate source to match reference."""
    if reference.size < sample_rate // 4 or candidate.size < sample_rate // 4:
        return 0.0
    size = min(reference.size, candidate.size)
    reference = reference[:size]
    candidate = candidate[:size]
    step = max(1, size // 4000)
    reference = reference[::step]
    candidate = candidate[::step]
    effective_rate = sample_rate / step
    reference = reference - float(np.mean(reference))
    candidate = candidate - float(np.mean(candidate))
    if not np.any(reference) or not np.any(candidate):
        return 0.0
    correlation = np.correlate(reference, candidate, mode="full")
    lags = np.arange(-candidate.size + 1, reference.size)
    max_lag = int(max_seconds * effective_rate)
    mask = np.abs(lags) <= max_lag
    if not np.any(mask):
        return 0.0
    best_lag = int(lags[mask][int(np.argmax(correlation[mask]))])
    return -best_lag / float(effective_rate)


def sync_angles(paths: List[str], start: float, duration: float,
                max_seconds: float = 5.0) -> List[float]:
    if not paths:
        return []
    reference = extract_pcm(paths[0], start, duration)
    offsets = [0.0]
    for path in paths[1:]:
        try:
            candidate = extract_pcm(path, start, duration)
            offsets.append(find_offset(reference, candidate, 8000,
                                       max_seconds))
        except RuntimeError:
            offsets.append(0.0)
    return offsets
