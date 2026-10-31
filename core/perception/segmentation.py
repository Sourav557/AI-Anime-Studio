"""Mask post-processing and mask-to-box utilities for panel segmentation."""
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np


def clean_mask(mask: np.ndarray, min_area: int = 64) -> np.ndarray:
    """Close small gaps and remove tiny connected components."""
    binary = (mask > 0).astype(np.uint8) * 255
    binary = cv2.morphologyEx(
        binary, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    cleaned = np.zeros_like(binary)
    for index in range(1, count):
        if stats[index, cv2.CC_STAT_AREA] >= min_area:
            cleaned[labels == index] = 255
    return cleaned


def mask_to_boxes(
    mask: np.ndarray,
    min_area: int = 256,
    min_width: int = 20,
    min_height: int = 20,
) -> List[Tuple[int, int, int, int]]:
    """Convert a binary panel mask into top-to-bottom bounding boxes."""
    binary = clean_mask(mask, min_area=min_area)
    count, _, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    boxes = []
    for index in range(1, count):
        x, y, w, h, area = stats[index]
        if area < min_area or w < min_width or h < min_height:
            continue
        boxes.append((int(x), int(y), int(w), int(h)))
    return sorted(boxes, key=lambda box: (box[1], box[0]))


def boxes_to_mask(
    boxes: Sequence[Tuple[int, int, int, int]],
    width: int,
    height: int,
) -> np.ndarray:
    mask = np.zeros((height, width), dtype=np.uint8)
    for x, y, w, h in boxes:
        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(width, x + w), min(height, y + h)
        if x2 > x1 and y2 > y1:
            mask[y1:y2, x1:x2] = 255
    return mask


def mask_polygon(mask: np.ndarray) -> Optional[List[float]]:
    contours, _ = cv2.findContours(
        (mask > 0).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < 4:
        return None
    approx = cv2.approxPolyDP(contour, 2.0, True)
    return [float(value) for point in approx.reshape(-1, 2) for value in point]
