"""Subject/active-face tracking for reframing vertical cuts."""
from __future__ import annotations

import os
from typing import List, Tuple

from core.agent.media_analysis import detect_faces


def _largest_center(boxes, width: int, height: int) -> Tuple[float, float]:
    box = max(boxes, key=lambda item: item[2] * item[3])
    x, y, w, h = box
    return ((x + w / 2.0) / max(1, width),
            (y + h / 2.0) / max(1, height))


def track_subject(source: str, samples: int = 8
                  ) -> List[Tuple[float, float]]:
    """Return smoothed normalized face centres across a video or image."""
    try:
        import cv2
    except ImportError:
        return []
    if source.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        image = cv2.imread(source)
        if image is None:
            return []
        height, width = image.shape[:2]
        faces = detect_faces(source)
        return [_largest_center(faces, width, height)] if faces else []
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        return []
    try:
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frames <= 0:
            return []
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        path = source
        centers = []
        step = max(1, frames // max(1, samples))
        for index in range(0, frames, step):
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                continue
            # detect_faces needs a file; use an in-memory temporary only when
            # OpenCV has no direct face API is too slow per frame. The YuNet
            # path below is the common one.
            if hasattr(cv2, "FaceDetectorYN"):
                model = os.path.join("models", "face",
                                     "face_detection_yunet_2023mar.onnx")
                if os.path.exists(model):
                    detector = cv2.FaceDetectorYN.create(
                        model, "", (width, height), 0.8, 0.3, 5000)
                    _count, faces = detector.detect(frame)
                    if faces is not None:
                        boxes = [(int(row[0]), int(row[1]),
                                  int(row[2]), int(row[3])) for row in faces]
                        if boxes:
                            centers.append(_largest_center(
                                boxes, width, height))
        if not centers:
            return []
        # Exponential smoothing limits crop jitter.
        smoothed = [centers[0]]
        for center in centers[1:]:
            old = smoothed[-1]
            smoothed.append((old[0] * 0.6 + center[0] * 0.4,
                             old[1] * 0.6 + center[1] * 0.4))
        return smoothed
    finally:
        capture.release()


def reframe_keyframes(centers: List[Tuple[float, float]], duration: float,
                      strength: float = 1.08) -> Tuple[list, list]:
    if not centers:
        return [], []
    if len(centers) == 1:
        centers = [centers[0], centers[0]]
    scale_points = []
    position_points = []
    for index, (x, y) in enumerate(centers):
        time = duration * index / (len(centers) - 1)
        scale_points.append({"time": round(time, 3),
                             "value": strength})
        position_points.append({
            "time": round(time, 3),
            "x": round((0.5 - x) * 100.0, 2),
            "y": round((0.5 - y) * 100.0, 2),
        })
    return scale_points, position_points


def apply_active_speaker(clip, duration: float | None = None) -> bool:
    """Apply tracked crop keyframes to a timeline clip."""
    centers = track_subject(str(clip.source_path))
    if not centers:
        return False
    scale, position = reframe_keyframes(
        centers, max(0.1, float(duration or clip.duration)))
    clip.scale = 1.08
    clip.scale_keyframes = scale
    clip.position_keyframes = position
    return True
