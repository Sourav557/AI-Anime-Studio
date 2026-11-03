"""Tests for white-margin trimming."""
import cv2
import numpy as np

from core.perception.trim import trim_white_bbox, trim_white_margins


def test_trim_outer_white_margin():
    image = np.full((300, 500, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (50, 40), (450, 260), (30, 80, 160), -1)
    bbox = trim_white_bbox(image)
    assert bbox == (50, 40, 401, 221)
    trimmed, returned = trim_white_margins(image)
    assert returned == bbox
    assert trimmed.shape[:2] == (221, 401)


def test_all_white_is_left_unchanged():
    image = np.full((300, 500, 3), 255, dtype=np.uint8)
    assert trim_white_bbox(image) == (0, 0, 500, 300)
