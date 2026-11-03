"""Trim outer white margins from a panel crop."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np


def trim_white_bbox(
    image: np.ndarray,
    threshold: int = 245,
    min_size: int = 20,
    white_ratio: float = 0.985,
) -> Tuple[int, int, int, int]:
    """Return the content bbox after removing only outer near-white bands."""
    if image is None or image.size == 0:
        raise ValueError("image is empty")
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    white = gray >= threshold

    top = 0
    while top < height and float(white[top].mean()) >= white_ratio:
        top += 1
    bottom = height
    while bottom > top and float(white[bottom - 1].mean()) >= white_ratio:
        bottom -= 1
    if top >= bottom:
        return (0, 0, width, height)

    left = 0
    while left < width and float(white[top:bottom, left].mean()) >= white_ratio:
        left += 1
    right = width
    while right > left and float(white[top:bottom, right - 1].mean()) >= white_ratio:
        right -= 1

    bbox = (left, top, right - left, bottom - top)
    if bbox[2] < min_size or bbox[3] < min_size:
        return (0, 0, width, height)
    return bbox


def trim_white_margins(
    image: np.ndarray,
    threshold: int = 245,
    min_size: int = 20,
) -> Tuple[np.ndarray, Tuple[int, int, int, int]]:
    bbox = trim_white_bbox(image, threshold=threshold, min_size=min_size)
    x, y, w, h = bbox
    return image[y:y + h, x:x + w], bbox


def main() -> int:
    parser = argparse.ArgumentParser(description="Trim outer white margins from a panel")
    parser.add_argument("source")
    parser.add_argument("output")
    args = parser.parse_args()
    image = cv2.imread(args.source)
    if image is None:
        raise SystemExit(f"cannot read image: {args.source}")
    cleaned, bbox = trim_white_margins(image)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(args.output, cleaned)
    print(f"trimmed bbox: {bbox}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
