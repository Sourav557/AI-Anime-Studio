"""Tests for core/ingest_comic.py."""
import os
import pytest
import numpy as np
import cv2
from core.ingest_comic import (
    comic_video_settings,
    ingest_comic_folder,
    slice_panels_from_image,
    trim_white_margins,
    usable_panel,
)

@pytest.fixture
def sample_comic_page(tmp_path):
    folder = tmp_path / "comic_pages"
    folder.mkdir()
    img_path = str(folder / "page_1.jpg")

    # Create a test image with white gaps (separator rows) and dark rectangles (panels)
    img = np.ones((800, 400, 3), dtype=np.uint8) * 255
    # Panel 1
    cv2.rectangle(img, (50, 50), (350, 300), (100, 100, 100), -1)
    # Panel 2
    cv2.rectangle(img, (50, 350), (350, 650), (150, 150, 150), -1)

    cv2.imwrite(img_path, img)
    return str(folder)

def test_text_only_panel_is_rejected(tmp_path):
    path = str(tmp_path / "text.png")
    img = np.ones((400, 300, 3), dtype=np.uint8) * 255
    cv2.putText(img, "CHATTER", (20, 220), cv2.FONT_HERSHEY_SIMPLEX,
                1.2, (0, 0, 0), 3)
    cv2.imwrite(path, img)
    assert usable_panel(path) is False


def test_wide_lettering_strip_is_rejected(tmp_path):
    path = str(tmp_path / "strip.png")
    img = np.ones((120, 800, 3), dtype=np.uint8) * 255
    cv2.putText(img, "CHATTER", (200, 90), cv2.FONT_HERSHEY_SIMPLEX,
                2.0, (0, 0, 0), 6)
    cv2.imwrite(path, img)
    assert usable_panel(path) is False


def test_illustrated_panel_is_accepted(tmp_path):
    path = str(tmp_path / "art.png")
    img = np.zeros((400, 300, 3), dtype=np.uint8)
    img[:, :] = (40, 90, 150)
    cv2.circle(img, (150, 200), 80, (240, 180, 60), -1)
    cv2.imwrite(path, img)
    assert usable_panel(path) is True


def test_trim_white_margins(tmp_path):
    img_path = str(tmp_path / "panel.png")
    img = np.ones((400, 300, 3), dtype=np.uint8) * 255
    img[100:300, 50:250] = 30
    cv2.imwrite(img_path, img)
    assert trim_white_margins(img_path) is True
    trimmed = cv2.imread(img_path)
    assert trimmed.shape[0] < 400
    assert trimmed.shape[1] < 300
    assert trimmed[10, 10].min() < 60


def test_portrait_page_gets_vertical_canvas(sample_comic_page):
    img_path = os.path.join(sample_comic_page, "page_1.jpg")
    settings = comic_video_settings(img_path)
    assert settings["width"] == 1080
    assert settings["height"] == 1920
    assert settings["aspect_ratio"] == "9:16"


def test_landscape_page_gets_wide_canvas(tmp_path):
    img_path = str(tmp_path / "page.jpg")
    img = np.ones((400, 800, 3), dtype=np.uint8) * 255
    cv2.imwrite(img_path, img)
    settings = comic_video_settings(img_path)
    assert settings["width"] == 1920
    assert settings["height"] == 1080
    assert settings["aspect_ratio"] == "16:9"


def test_slice_panels(sample_comic_page, tmp_path):
    panels_dir = str(tmp_path / "panels")
    img_path = os.path.join(sample_comic_page, "page_1.jpg")
    panels = slice_panels_from_image(img_path, panels_dir, min_height=50)
    assert len(panels) >= 2
    for p in panels:
        assert os.path.exists(p)
