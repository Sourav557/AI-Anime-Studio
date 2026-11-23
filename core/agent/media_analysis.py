"""Local media analysis for the editing agent: faces, beats, silence, music."""
from __future__ import annotations

import os
import wave
from pathlib import Path
from typing import List, Tuple

import numpy as np


def detect_faces(image_path: str) -> List[Tuple[int, int, int, int]]:
    """Return face boxes (x, y, width, height) or an empty list."""
    try:
        import cv2
    except ImportError:
        return []
    image = cv2.imread(image_path)
    if image is None:
        return []
    if hasattr(cv2, "CascadeClassifier"):
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        boxes = cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
        return [tuple(int(value) for value in box) for box in boxes]
    # Fallback for stripped OpenCV builds: largest skin-tone region.
    blue, green, red = cv2.split(image)
    mask = ((red > 95) & (green > 40) & (blue > 20)
            & (red > green) & (red > blue)).astype("uint8")
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)
    boxes = []
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        if area < image.shape[0] * image.shape[1] * 0.01:
            continue
        if width < 30 or height < 30:
            continue
        boxes.append((int(x), int(y), int(width), int(height)))
    return boxes


def _read_wav(path: str) -> Tuple[np.ndarray, int]:
    with wave.open(path, "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        data = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError("Only 16-bit WAV analysis is supported.")
    samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def detect_silence(path: str, threshold_db: float = -40.0,
                   min_seconds: float = 0.25) -> List[Tuple[float, float]]:
    """Return silent intervals in seconds from a WAV file."""
    samples, rate = _read_wav(path)
    window = max(1, int(rate * 0.05))
    count = len(samples) // window
    if count == 0:
        return []
    rms = np.sqrt(np.mean(
        samples[:count * window].reshape(count, window) ** 2, axis=1))
    db = 20 * np.log10(np.maximum(rms, 1e-6))
    silent = db < threshold_db
    intervals = []
    start = None
    for index, value in enumerate(silent):
        if value and start is None:
            start = index * window / rate
        elif not value and start is not None:
            end = index * window / rate
            if end - start >= min_seconds:
                intervals.append((round(start, 2), round(end, 2)))
            start = None
    if start is not None:
        end = count * window / rate
        if end - start >= min_seconds:
            intervals.append((round(start, 2), round(end, 2)))
    return intervals


def detect_bpm(path: str) -> float:
    """Estimate BPM from an energy envelope (60-180 BPM)."""
    samples, rate = _read_wav(path)
    window = max(1, int(rate * 0.02))
    count = len(samples) // window
    if count < 8:
        return 0.0
    energy = np.sqrt(np.mean(
        samples[:count * window].reshape(count, window) ** 2, axis=1))
    energy = np.diff(energy)
    energy[energy < 0] = 0
    peaks = []
    threshold = energy.mean() + energy.std() * 1.5
    for index in range(1, len(energy) - 1):
        if (energy[index] > threshold
                and energy[index] >= energy[index - 1]
                and energy[index] >= energy[index + 1]):
            peaks.append(index * window / rate)
    if len(peaks) < 2:
        return 0.0
    gaps = np.diff(peaks)
    gaps = gaps[(gaps > 0.25) & (gaps < 1.5)]
    if len(gaps) == 0:
        return 0.0
    bpm = 60.0 / float(np.median(gaps))
    while bpm < 60:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    return round(bpm, 1)


def pick_music(folder: str, min_seconds: float = 1.0) -> str:
    """Pick the first usable audio file in a local music folder."""
    if not folder or not os.path.isdir(folder):
        return ""
    for path in sorted(Path(folder).glob("*")):
        if path.suffix.lower() not in (".wav", ".mp3", ".m4a", ".ogg"):
            continue
        try:
            from core.ffmpeg_utils import probe
            if float(probe(str(path)).get("duration", 0)) >= min_seconds:
                return str(path)
        except Exception:
            continue
    return ""
