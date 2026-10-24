"""Panel detection interface and confidence-scored OpenCV gutter detector."""
import logging
import os
from dataclasses import dataclass
from typing import List, Protocol, Tuple

import cv2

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
) -> Tuple[List[str], List[PanelBox]]:
    boxes = OpenCVGutterDetector().detect(image_path, min_height=min_height)
    return crop_panels(image_path, output_dir, boxes), boxes
