"""Shot-boundary backends: PySceneDetect fallback and optional TransNetV2 command."""
import json
import logging
import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Protocol

from scenedetect import ContentDetector, detect

logger = logging.getLogger(__name__)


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
        scenes = detect(video_path, ContentDetector(threshold=self.threshold))
        return [Shot(scene[0].get_seconds(), scene[1].get_seconds()) for scene in scenes]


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
    if backend in ("", "pyscenedetect", "scene"):
        return PySceneDetectShotDetector(
            threshold=float(settings.get("scene_threshold", 27.0)))
    if backend in ("transnetv2", "transnet"):
        command = settings.get("transnetv2_command")
        if not command:
            raise ValueError(
                "shot_backend=transnetv2 requires settings['transnetv2_command'] "
                "pointing to a local JSON wrapper.")
        return TransNetV2CommandDetector(command)
    raise ValueError(f"Unknown shot backend: {backend}")
