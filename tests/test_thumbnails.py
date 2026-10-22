"""Tests for thumbnail generation."""
import os
import pytest
from core.project import Project, Segment, Visual
from core.thumbnails.compose import compose_thumbnails

def test_compose_thumbnails(tmp_path):
    img_path = str(tmp_path / "test_frame.jpg")
    import cv2
    import numpy as np
    img = np.zeros((720, 1280, 3), dtype=np.uint8) + 200
    cv2.imwrite(img_path, img)

    proj = Project(name="thumb_test")
    seg = Segment(id=1, visual=Visual(type="image", file=img_path))
    proj.add_segment(seg)

    out_dir = str(tmp_path / "thumbs")
    files = compose_thumbnails(proj, output_dir=out_dir)
    assert len(files) == 3
    for f in files:
        assert os.path.exists(f)
        assert os.path.getsize(f) <= 2 * 1024 * 1024  # under 2 MB
