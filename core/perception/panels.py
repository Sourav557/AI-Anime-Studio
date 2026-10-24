"""Panel detection interface and confidence-scored OpenCV gutter detector."""
import json
import logging
import os
import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Protocol, Tuple

import cv2

from core.perception.calibration import ConfidenceCalibrator

logger = logging.getLogger(__name__)


@dataclass
class PanelBox:
    x: int
    y: int
    width: int
    height: int
    confidence: float

    def to_dict(self):
        return {
            "x": self.x, "y": self.y, "width": self.width,
            "height": self.height, "confidence": self.confidence,
        }


class PanelDetector(Protocol):
    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        ...


class OpenCVGutterDetector:
    """Whitespace-backed panel detector; the deterministic fallback backend."""

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        img = cv2.imread(image_path)
        if img is None:
            raise ValueError(f"Failed to read image {image_path}")
        height, width, _ = img.shape
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        row_means = gray.mean(axis=1)
        whitespace = row_means > 235
        boxes: List[PanelBox] = []
        start = None
        for y, is_gap in enumerate(whitespace):
            if not is_gap and start is None:
                start = y
            elif is_gap and start is not None:
                end = y
                if end - start >= min_height:
                    top_gap = start == 0 or bool(whitespace[max(0, start - 3):start].any())
                    bottom_gap = end == height or bool(whitespace[end:min(height, end + 3)].any())
                    confidence = 0.92 if top_gap and bottom_gap else 0.72
                    boxes.append(PanelBox(0, start, width, end - start, confidence))
                start = None
        if start is not None:
            end = height
            if end - start >= min_height:
                boxes.append(PanelBox(0, start, width, end - start, 0.7))
        if not boxes:
            boxes = [PanelBox(0, 0, width, height, 0.35)]
        return boxes


class CommandPanelDetector:
    """Run a local YOLOX/SAM2 wrapper that emits JSON panel boxes."""

    def __init__(self, command: str):
        self.command = command

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        argv = shlex.split(self.command) + [image_path]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise RuntimeError(f"Could not run panel detector: {exc}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"Panel detector failed ({result.returncode}): {result.stderr.strip()}")
        try:
            payload = json.loads(result.stdout)
            return [PanelBox(
                int(row["x"]), int(row["y"]), int(row["width"]),
                int(row["height"]), float(row.get("confidence", 0.5)))
                for row in payload["panels"]]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                "Panel detector must print JSON like "
                '{"panels":[{"x":0,"y":0,"width":100,"height":200,"confidence":0.9}]}'
            ) from exc


class CalibratedPanelDetector:
    def __init__(self, base: PanelDetector, calibrator: ConfidenceCalibrator):
        self.base = base
        self.calibrator = calibrator

    def detect(self, image_path: str, min_height: int = 100) -> List[PanelBox]:
        boxes = self.base.detect(image_path, min_height=min_height)
        for box in boxes:
            box.confidence = self.calibrator.calibrate(box.confidence)
        return boxes


def get_panel_detector(settings: Optional[dict] = None) -> PanelDetector:
    settings = settings or {}
    backend = str(settings.get("panel_backend", "opencv")).lower()
    if backend in ("", "opencv", "gutter"):
        detector: PanelDetector = OpenCVGutterDetector()
    elif backend in ("yolox", "sam2", "learned", "command"):
        command = settings.get("panel_command")
        if not command:
            raise ValueError(
                f"panel_backend={backend} requires settings['panel_command'] "
                "pointing to a local YOLOX/SAM2 JSON wrapper.")
        detector = CommandPanelDetector(command)
    else:
        raise ValueError(f"Unknown panel backend: {backend}")
    calibration_path = settings.get("panel_calibration")
    if calibration_path and os.path.exists(calibration_path):
        detector = CalibratedPanelDetector(
            detector, ConfidenceCalibrator.load(calibration_path))
    return detector


def crop_panels(image_path: str, output_dir: str, boxes: List[PanelBox]) -> List[str]:
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Failed to read image {image_path}")
    os.makedirs(output_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(image_path))[0]
    paths = []
    for index, box in enumerate(boxes, start=1):
        crop = img[box.y:box.y + box.height, box.x:box.x + box.width]
        out_path = os.path.join(output_dir, f"{base}_panel_{index}.jpg")
        cv2.imwrite(out_path, crop)
        paths.append(out_path)
    return paths


def detect_and_crop(
    image_path: str,
    output_dir: str,
    min_height: int = 100,
    detector: Optional[PanelDetector] = None,
) -> Tuple[List[str], List[PanelBox]]:
    boxes = (detector or OpenCVGutterDetector()).detect(image_path, min_height=min_height)
    return crop_panels(image_path, output_dir, boxes), boxes
