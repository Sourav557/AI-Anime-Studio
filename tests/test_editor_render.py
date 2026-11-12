"""End-to-end render test for the native Assemble timeline."""
import os

from core.editor.model import Timeline, TimelineClip
from core.editor.render import render_timeline
from core.project import Project, Segment, Visual


def test_render_overlay_and_caption(tmp_path):
    image = os.path.abspath("docs/screenshots/app_running.png")
    project = Project(
        name="editor",
        settings={"width": 320, "height": 568, "fps": 15,
                  "quality_preset": "Draft"},
        segments=[Segment(id=1, visual=Visual(
            type="image", file=image, start=0, end=2))],
    )
    timeline = Timeline.from_project(project)
    timeline.add(TimelineClip(
        image, start=0.5, duration=0.8, track=1, media_type="image"))
    timeline.add(TimelineClip(
        "", start=0.2, duration=1.0, track=3,
        media_type="caption", role="caption", text="Editor caption"))
    output = tmp_path / "out.mp4"
    render_timeline(timeline, str(output), project.settings)
    assert output.exists()
    assert output.stat().st_size > 1000
