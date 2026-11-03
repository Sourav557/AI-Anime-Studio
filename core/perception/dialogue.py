"""Conservative speech-bubble removal for recap panels.

Only bright, low-saturation regions containing dark ink are cleared.  The
artwork outside the bubble is left untouched; this is deliberately not a
general inpainting model.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np


def find_dialogue_mask(image: np.ndarray) -> np.ndarray:
    """Return a uint8 mask for bright bubble/text regions in a panel image."""
    if image is None or image.size == 0:
        raise ValueError("image is empty")
    if image.ndim == 2:
        gray = image
        color = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    else:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        color = image

    saturation = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)[:, :, 1]
    bright = ((gray > 205) & (saturation < 75)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, kernel)
    bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(
        bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    page_area = max(1, gray.shape[0] * gray.shape[1])
    result = np.zeros(gray.shape, dtype=np.uint8)
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < page_area * 0.004 or area > page_area * 0.42:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        if w < 18 or h < 14:
            continue
        if w * h > page_area * 0.55:
            continue
        inside = np.zeros(gray.shape, dtype=np.uint8)
        cv2.drawContours(inside, [contour], -1, 255, -1)
        region = inside > 0
        if not region.any():
            continue
        white_fraction = float((gray[region] > 205).mean())
        dark_fraction = float((gray[region] < 100).mean())
        # A bubble is mostly pale and contains dark lettering.
        if white_fraction >= 0.45 and dark_fraction >= 0.004:
            result = cv2.bitwise_or(result, inside)
    return result


def bubble_boxes(image: np.ndarray) -> list[Tuple[int, int, int, int]]:
    """Return bounding boxes for detected bubble regions in one panel."""
    mask = find_dialogue_mask(image)
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    boxes = []
    for index in range(1, count):
        x, y, w, h, area = stats[index]
        if area >= 80:
            boxes.append((int(x), int(y), int(w), int(h)))
    return boxes


def trim_panel_bbox(
    bbox: Tuple[int, int, int, int],
    bubbles: list[Tuple[int, int, int, int]],
    min_size: int = 30,
    gap: int = 2,
    edge_margin: float = 0.05,
    min_area_ratio: float = 0.30,
) -> Tuple[int, int, int, int]:
    """Shrink a panel to exclude bubbles touching one of its edges.

    Bubble boxes strictly inside the panel are deliberately ignored: trimming
    those would cut through artwork and produce a useless sliver.
    """
    original = (int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3]))
    x, y, w, h = original
    original_area = max(1, w * h)
    for bx, by, bw, bh in sorted(bubbles, key=lambda item: item[2] * item[3],
                                  reverse=True):
        if bx + bw <= x or bx >= x + w or by + bh <= y or by >= y + h:
            continue
        if edge_margin > 0:
            margin = max(2, int(min(w, h) * edge_margin))
            touches_edge = (
                by <= y + margin or by + bh >= y + h - margin
                or bx <= x + margin or bx + bw >= x + w - margin
            )
            if not touches_edge:
                continue
        candidates = []
        top = by + bh + gap
        if top <= y + h - min_size:
            candidates.append((x, top, w, y + h - top))
        bottom = by - gap
        if bottom >= y + min_size:
            candidates.append((x, y, w, bottom - y))
        left = bx + bw + gap
        if left <= x + w - min_size:
            candidates.append((left, y, x + w - left, h))
        right = bx - gap
        if right >= x + min_size:
            candidates.append((x, y, right - x, h))
        if not candidates:
            continue
        candidate = max(candidates, key=lambda item: item[2] * item[3])
        # Do not destroy most of the artwork just to remove a bubble.
        if candidate[2] * candidate[3] < original_area * min_area_ratio:
            return original
        x, y, w, h = candidate
    return x, y, w, h


def clean_dialogue(
    image: np.ndarray,
    fill: Tuple[int, int, int] = (255, 255, 255),
) -> Tuple[np.ndarray, np.ndarray]:
    """Return (cleaned image, mask) with detected bubble interiors filled."""
    if image is None or image.size == 0:
        raise ValueError("image is empty")
    mask = find_dialogue_mask(image)
    cleaned = image.copy()
    if mask.any():
        if cleaned.ndim == 2:
            cleaned[mask > 0] = fill[0]
        else:
            cleaned[mask > 0] = fill
    return cleaned, mask


def clean_file(source: str, output: str) -> Tuple[int, int]:
    image = cv2.imread(source)
    if image is None:
        raise ValueError(f"cannot read image: {source}")
    cleaned, mask = clean_dialogue(image)
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(output, cleaned)
    return int(mask.any()), int(mask.sum())


def main() -> int:
    parser = argparse.ArgumentParser(description="Remove speech bubbles from a panel")
    parser.add_argument("source")
    parser.add_argument("output")
    args = parser.parse_args()
    changed, pixels = clean_file(args.source, args.output)
    print(f"bubble regions found: {changed}; masked pixels: {pixels}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
