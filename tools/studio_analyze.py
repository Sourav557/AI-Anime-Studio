"""Studio analysis worker, run with the Python 3.11 model environment."""
from __future__ import annotations

import json
import os
import sys

import numpy as np


def _faces(path):
    import cv2
    image = cv2.imread(path)
    if image is None:
        return []
    model = os.path.join("models", "face",
                         "face_detection_yunet_2023mar.onnx")
    height, width = image.shape[:2]
    if hasattr(cv2, "FaceDetectorYN") and os.path.exists(model):
        detector = cv2.FaceDetectorYN.create(model, "", (width, height), 0.8)
        _count, faces = detector.detect(image)
        if faces is not None:
            return [[float(v) for v in row[:4]] for row in faces]
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return [[float(v) for v in row] for row in cascade.detectMultiScale(gray)]


def _beat(path):
    import librosa
    samples, rate = librosa.load(path, sr=None, mono=True)
    tempo, beats = librosa.beat.beat_track(y=samples, sr=rate)
    value = float(np.atleast_1d(tempo)[0])
    times = librosa.frames_to_time(beats, sr=rate)
    return {"bpm": value, "beats": [round(float(t), 3) for t in times]}


def _music(folder):
    import librosa
    rows = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith((".wav", ".mp3", ".m4a", ".ogg")):
            continue
        path = os.path.join(folder, name)
        try:
            samples, rate = librosa.load(path, sr=None, mono=True)
            tempo, _ = librosa.beat.beat_track(y=samples, sr=rate)
            rows.append({
                "path": path,
                "bpm": float(np.atleast_1d(tempo)[0]),
                "energy": float(np.sqrt(np.mean(samples ** 2))),
                "duration": len(samples) / rate,
            })
        except Exception:
            continue
    return rows


def main() -> int:
    mode = sys.argv[1]
    target = sys.argv[2]
    if mode == "faces":
        result = _faces(target)
    elif mode == "beat":
        result = _beat(target)
    elif mode == "music":
        result = _music(target)
    else:
        raise SystemExit(f"unknown mode: {mode}")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
