"""Tests for core/ingest_comic.py."""
import os
import pytest
import numpy as np
import cv2
from core.ingest_comic import slice_panels_from_image, ingest_comic_folder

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

def test_slice_panels(sample_comic_page, tmp_path):
    panels_dir = str(tmp_path / "panels")
    img_path = os.path.join(sample_comic_page, "page_1.jpg")
    panels = slice_panels_from_image(img_path, panels_dir, min_height=50)
    assert len(panels) >= 2
    for p in panels:
        assert os.path.exists(p)
