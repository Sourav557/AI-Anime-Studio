"""Tests for thumbnail generation, persistence, and UI integration."""
import os
import pytest
from core.project import Project, Segment, Visual, save_project, load_project
from core.thumbnails.compose import compose_thumbnails

def test_compose_thumbnails(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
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

    # Test persistence in project.json
    rel_files = [os.path.relpath(f, os.getcwd()) for f in files]
    proj.thumbnails = rel_files
    proj.selected_thumbnail = rel_files[0]

    proj_json_path = str(tmp_path / "project.json")
    save_project(proj, proj_json_path)

    loaded_proj = load_project(proj_json_path)
    assert len(loaded_proj.thumbnails) == 3
    assert loaded_proj.selected_thumbnail == rel_files[0]
    for tf in loaded_proj.thumbnails:
        assert os.path.exists(tf)

