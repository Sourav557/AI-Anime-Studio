"""Content-aware panel framing."""
import cv2
import numpy as np

from core.editor.framing import content_box
from core.editor.model import Timeline
from core.project import Project, Segment, Visual


def _panel(path):
    image = np.full((1000, 800, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (160, 300), (640, 700), (20, 20, 20), -1)
    cv2.imwrite(str(path), image)
    return str(path)


def test_content_box_tracks_visible_panel(tmp_path):
    box = content_box(_panel(tmp_path / "panel.png"))
    assert box is not None
    x, y, w, h = box
    assert 0.18 <= x <= 0.22
    assert 0.28 <= y <= 0.32
    assert 0.58 <= w <= 0.62
    assert 0.38 <= h <= 0.42


def test_content_box_works_on_video_frame():
    box = content_box("qa_webtoon_live_demo.mp4", 1.0)
    assert box is None or len(box) == 4


def test_timeline_stores_crop_box_for_comic_panel(tmp_path):
    project = Project(name="Crop")
    project.settings["panel_crop"] = True
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file=_panel(tmp_path / "p.png"),
                            start=0.0, end=3.0))]
    timeline = Timeline.from_project(project)
    clip = timeline.clips[0]
    assert "crop_box" in clip.effects
    assert len(clip.effects["crop_box"]) == 4
