"""Performance budget tests for the Assemble editor."""
import sys
import time

import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

from core.editor.model import Timeline, TimelineClip
from core.editor.storage import load_timeline, save_timeline
from core.project import Project, Segment, Visual
from ui.components.timeline_editor import TimelineEditorView


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_large_timeline_is_virtualized(qapp, tmp_path):
    image_path = tmp_path / "panel.png"
    Image.new("RGB", (64, 64), (30, 30, 40)).save(image_path)
    segments = [
        Segment(id=index, visual=Visual(
            type="image", file=str(image_path), start=0, end=1))
        for index in range(1, 501)
    ]
    project = Project(
        settings={"width": 1080, "height": 1920, "fps": 30},
        segments=segments,
    )
    view = TimelineEditorView(project=project)
    view.resize(1600, 900)
    start = time.perf_counter()
    view.show()
    qapp.processEvents()
    elapsed = time.perf_counter() - start
    try:
        assert elapsed < 3.0, f"startup took {elapsed:.2f}s"
        assert len(view.canvas.thumb_labels) < 120
        start = time.perf_counter()
        view.canvas.grab()
        paint_elapsed = time.perf_counter() - start
        assert paint_elapsed < 1.0, f"paint took {paint_elapsed:.2f}s"
    finally:
        view.close()


def test_thousand_clip_project_roundtrip(tmp_path):
    timeline = Timeline(name="large")
    for index in range(1000):
        timeline.add(TimelineClip(
            f"clip_{index}.mp4", start=index, duration=1.0,
            track=0))
    project_path = tmp_path / "large.json"
    start = time.perf_counter()
    save_timeline(timeline, str(project_path), create_version=True)
    restored = load_timeline(str(project_path))
    elapsed = time.perf_counter() - start
    assert restored is not None
    assert len(restored.clips) == 1000
    assert elapsed < 2.0, f"round-trip took {elapsed:.2f}s"
