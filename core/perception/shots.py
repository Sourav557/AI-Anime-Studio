"""Shot-boundary backends: PySceneDetect, OpenCV fallback, TransNetV2 command."""
import json
import logging
import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Protocol

try:
    from scenedetect import ContentDetector, detect
except ImportError:  # optional dependency: app/CLI must start without it
    ContentDetector = None
    detect = None

logger = logging.getLogger(__name__)


def scenedetect_available() -> bool:
    return detect is not None


@dataclass
class Shot:
    start: float
    end: float


class ShotDetector(Protocol):
    def detect(self, video_path: str) -> List[Shot]:
        ...


class PySceneDetectShotDetector:
    def __init__(self, threshold: float = 27.0):
        self.threshold = threshold

    def detect(self, video_path: str) -> List[Shot]:
        if not scenedetect_available():
            raise RuntimeError(
                "Scene detection needs the optional 'scenedetect' package "
                "(pip install scenedetect). Install it to enable shot "
                "detection, or choose another shot_backend.")
        scenes = detect(video_path, ContentDetector(threshold=self.threshold))
        return [Shot(scene[0].get_seconds(), scene[1].get_seconds()) for scene in scenes]


class OpenCVShotDetector:
    """Dependency-light shot detector used when PySceneDetect is absent.

    Samples frames at a bounded rate and starts a new shot when the mean
    absolute frame difference crosses the threshold. This keeps video and
    StoryCore ingest working on a clean install instead of failing the
    whole pipeline for an optional package.
    """

    def __init__(self, threshold: float = 27.0, min_shot_seconds: float = 0.5):
        # PySceneDetect's content threshold is not on the same scale as a
        # 0-255 mean frame difference; map the familiar default to a
        # conservative cut sensitivity.
        self.threshold = max(10.0, min(80.0, float(threshold) * 0.75))
        self.min_shot_seconds = max(0.1, float(min_shot_seconds))

    def detect(self, video_path: str) -> List[Shot]:
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise RuntimeError(
                "Shot detection needs either the optional 'scenedetect' "
                "package or OpenCV (opencv-python). Install one of them "
                "to enable video ingest.") from exc
        capture = cv2.VideoCapture(video_path)
        if not capture.isOpened():
            raise RuntimeError(f"Could not open video for shot detection: {video_path}")
        try:
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_count = float(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            if fps <= 0:
                fps = 25.0
            duration = frame_count / fps if frame_count > 0 else 0.0
            # At most four samples per second: enough for recap shot cuts,
            # bounded CPU/memory on long episodes.
            step = max(1, int(round(fps / 4.0)))
            boundaries = [0.0]
            previous = None
            frame_index = 0
            last_time = 0.0
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                timestamp = frame_index / fps
                last_time = timestamp
                if frame_index % step == 0:
                    small = cv2.resize(frame, (96, 54))
                    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                    if previous is not None:
                        difference = float(np.mean(cv2.absdiff(gray, previous)))
                        if (difference >= self.threshold
                                and timestamp - boundaries[-1] >= self.min_shot_seconds):
                            boundaries.append(timestamp)
                    previous = gray
                frame_index += 1
            end = duration or (last_time + 1.0 / fps)
            if end <= 0:
                return []
            boundaries = [point for point in boundaries if point < end]
            if not boundaries:
                boundaries = [0.0]
            shots = []
            for index, start in enumerate(boundaries):
                shot_end = boundaries[index + 1] if index + 1 < len(boundaries) else end
                if shot_end > start:
                    shots.append(Shot(float(start), float(shot_end)))
            return shots or [Shot(0.0, float(end))]
        finally:
            capture.release()


class TransNetV2CommandDetector:
    """Run a local TransNetV2 wrapper and parse its JSON output.

    The wrapper is a deliberate boundary: model weights and TensorFlow/PyTorch
    runtime stay outside the desktop app until we have a validated export.
    """

    def __init__(self, command: str):
        self.command = command

    def detect(self, video_path: str) -> List[Shot]:
        argv = shlex.split(self.command) + [video_path]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise RuntimeError(f"Could not run TransNetV2 command: {exc}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"TransNetV2 command failed ({result.returncode}): {result.stderr.strip()}")
        try:
            payload = json.loads(result.stdout)
            return [Shot(float(row["start"]), float(row["end"]))
                    for row in payload["shots"]]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                "TransNetV2 command must print JSON like "
                '{"shots":[{"start":0.0,"end":2.4}]}') from exc


def get_shot_detector(settings: Optional[dict] = None) -> ShotDetector:
    settings = settings or {}
    backend = str(settings.get("shot_backend", "pyscenedetect")).lower()
    if backend in ("opencv", "cv2", "fallback"):
        return OpenCVShotDetector(
            threshold=float(settings.get("scene_threshold", 27.0)))
    if backend in ("", "pyscenedetect", "scene"):
        threshold = float(settings.get("scene_threshold", 27.0))
        if scenedetect_available():
            return PySceneDetectShotDetector(threshold=threshold)
        logger.warning(
            "PySceneDetect is not installed; using the OpenCV shot "
            "detector fallback.")
        return OpenCVShotDetector(threshold=threshold)
    if backend in ("transnetv2", "transnet"):
        command = settings.get("transnetv2_command")
        if not command:
            raise ValueError(
                "shot_backend=transnetv2 requires settings['transnetv2_command'] "
                "pointing to a local JSON wrapper.")
        return TransNetV2CommandDetector(command)
    raise ValueError(f"Unknown shot backend: {backend}")
