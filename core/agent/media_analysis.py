"""Local media analysis for the editing agent: faces, beats, silence, music."""
from __future__ import annotations

import os
import wave
from pathlib import Path
from typing import List, Tuple

import numpy as np


def detect_faces(image_path: str) -> List[Tuple[int, int, int, int]]:
    """Return face boxes (x, y, width, height) or an empty list."""
    from core.agent.studio_bridge import run as studio_run
    studio = studio_run("faces", image_path)
    if studio:
        return [tuple(int(v) for v in box) for box in studio]
    try:
        import cv2
    except ImportError:
        return []
    image = cv2.imread(image_path)
    if image is None:
        return []
    model = os.path.join("models", "face",
                         "face_detection_yunet_2023mar.onnx")
    if hasattr(cv2, "FaceDetectorYN") and os.path.exists(model):
        try:
            height, width = image.shape[:2]
            detector = cv2.FaceDetectorYN.create(
                model, "", (width, height), 0.8, 0.3, 5000)
            _count, faces = detector.detect(image)
            if faces is not None:
                return [(int(row[0]), int(row[1]),
                         int(row[2]), int(row[3])) for row in faces]
        except Exception:
            pass
    if hasattr(cv2, "CascadeClassifier"):
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        boxes = cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
        if len(boxes):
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
    try:
        handle = wave.open(path, "rb")
    except (wave.Error, OSError, EOFError) as exc:
        raise ValueError(f"Not a readable WAV file: {path}") from exc
    with handle:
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
    """Estimate BPM; prefer the librosa studio runtime when available."""
    from core.agent.studio_bridge import run as studio_run
    studio = studio_run("beat", path)
    if isinstance(studio, dict) and studio.get("bpm"):
        return float(studio["bpm"])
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
    # Refine with autocorrelation of the onset envelope.
    centered = energy - energy.mean()
    correlation = np.correlate(centered, centered, mode="full")[len(centered) - 1:]
    low_lag = max(1, int(60.0 / 180.0 / (window / rate)))
    high_lag = min(len(correlation) - 1,
                   int(60.0 / 60.0 / (window / rate)))
    if high_lag > low_lag:
        lag = low_lag + int(np.argmax(correlation[low_lag:high_lag]))
        candidate = 60.0 / (lag * window / rate)
        if 60.0 <= candidate <= 180.0:
            bpm = candidate
    return round(bpm, 1)


def pick_music(folder: str, min_seconds: float = 1.0,
               mood: str = "") -> str:
    """Pick a usable music file, preferring names matching the mood."""
    if not folder or not os.path.isdir(folder):
        return ""
    words = [word for word in mood.lower().split() if len(word) > 2]
    from core.agent.studio_bridge import run as studio_run
    rows = studio_run("music", folder)
    if rows:
        for row in rows:
            score = sum(1 for word in words
                        if word in Path(row["path"]).stem.lower())
            row["score"] = score
        rows.sort(key=lambda row: (-row["score"], -row["energy"]))
        return rows[0]["path"]
    candidates = []
    for path in sorted(Path(folder).glob("*")):
        if path.suffix.lower() not in (".wav", ".mp3", ".m4a", ".ogg"):
            continue
        try:
            from core.ffmpeg_utils import probe
            duration = float(probe(str(path)).get("duration", 0))
            if duration < min_seconds:
                continue
            score = sum(1 for word in words if word in path.stem.lower())
            candidates.append((score, str(path)))
        except Exception:
            continue
    if not candidates:
        return ""
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][1]


def pick_sfx(folder: str) -> str:
    return pick_music(folder, min_seconds=0.05)


def active_speaker(image_path: str) -> Tuple[int, int, int, int]:
    """Largest face/subject box; empty tuple when none is found."""
    boxes = detect_faces(image_path)
    return max(boxes, key=lambda box: box[2] * box[3]) if boxes else ()
