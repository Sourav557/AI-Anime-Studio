"""Synthetic motion-tracking regression test."""
import shutil
import tempfile

import pytest

pytest.importorskip("cv2")
import cv2
import numpy as np

from core.editor.tracking import track_point


def test_tracker_follows_moving_square():
    folder = tempfile.mkdtemp()
    path = f"{folder}/move.avi"
    writer = cv2.VideoWriter(
        path, cv2.VideoWriter_fourcc(*"MJPG"), 15, (160, 160))
    for index in range(30):
        frame = np.zeros((160, 160, 3), dtype=np.uint8)
        x = 20 + index * 3
        cv2.rectangle(frame, (x, 50), (x + 24, 74), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    try:
        points = track_point(path, 0, 1.9, 0.15, 0.4, sample_fps=8)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert len(points) >= 5
    assert points[-1]["x"] > points[0]["x"] + 0.2
