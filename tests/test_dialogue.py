"""Tests for speech-bubble removal."""
import cv2
import numpy as np

from core.perception.dialogue import (
    bubble_boxes, clean_dialogue, clean_file, find_dialogue_mask, trim_panel_bbox,
)


def _bubble_panel():
    image = np.full((300, 500, 3), 80, dtype=np.uint8)
    cv2.ellipse(image, (250, 150), (180, 100), 0, 0, 360, (255, 255, 255), -1)
    cv2.ellipse(image, (250, 150), (180, 100), 0, 0, 360, (0, 0, 0), 3)
    cv2.putText(image, "HELLO THERE", (110, 145),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 4)
    cv2.rectangle(image, (20, 240), (120, 280), (20, 120, 220), -1)
    return image


def test_bubble_mask_and_clean_keep_art():
    image = _bubble_panel()
    mask = find_dialogue_mask(image)
    assert mask.any()
    cleaned, _ = clean_dialogue(image)
    assert tuple(cleaned[150, 250]) == (255, 255, 255)
    assert tuple(cleaned[260, 70]) == (20, 120, 220)


def test_bubble_trim_shrinks_panel():
    image = _bubble_panel()
    boxes = bubble_boxes(image)
    assert boxes
    trimmed = trim_panel_bbox(
        (0, 0, 500, 300), boxes, edge_margin=0.0, min_area_ratio=0.0)
    assert trimmed != (0, 0, 500, 300)
    assert trimmed[2] * trimmed[3] < 500 * 300


def test_clean_file_writes_output(tmp_path):
    source = tmp_path / "panel.png"
    target = tmp_path / "panel_clean.png"
    cv2.imwrite(str(source), _bubble_panel())
    changed, pixels = clean_file(str(source), str(target))
    assert changed == 1
    assert pixels > 0
    assert target.exists()
