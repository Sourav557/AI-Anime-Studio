"""Source burned-in text detection."""
import cv2
import numpy as np

from core.editor.source_text import detect_source_captions


def _image(path, text=None):
    image = np.full((1920, 1080, 3), 255, dtype=np.uint8)
    if text:
        cv2.putText(image, text, (60, 1500), cv2.FONT_HERSHEY_SIMPLEX,
                    2.0, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.imwrite(str(path), image)
    return str(path)


def test_detects_large_burned_in_text(tmp_path):
    result = detect_source_captions(_image(
        tmp_path / "text.png", "He was hiding in the archive"))
    assert result["has_source_captions"] is True


def test_rejects_blank_frame(tmp_path):
    result = detect_source_captions(_image(tmp_path / "blank.png"))
    assert result["has_source_captions"] is False
