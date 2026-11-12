"""End-to-end render test for the native Assemble timeline."""
import os

from core.editor.model import Timeline, TimelineClip
from core.editor.render import (
    _map_time, _transition_plan, _write_captions, render_timeline,
)
from core.project import Project, Segment, Visual
from core.render.long_video import _effect_filters


def test_effect_filters_include_eq_and_fades():
    segment = Segment(id=1, analysis_data={"effects": {
        "brightness": 0.1, "contrast": 1.2, "saturation": 0.8,
        "fade_in": 0.5, "fade_out": 0.7}})
    filters = _effect_filters(segment, 3.0)
    assert "eq=" in filters
    assert "fade=t=in" in filters
    assert "fade=t=out" in filters


def test_caption_style_is_used(tmp_path):
    clip = TimelineClip("", start=0, duration=1, track=3,
                        media_type="caption", role="caption", text="Hi")
    path = tmp_path / "captions.ass"
    _write_captions([clip], str(path), 1080, 1920,
                    {"font_size": 72, "position": "top", "color": "#FF0000"})
    content = path.read_text(encoding="utf-8")
    assert "Arial,72" in content
    assert "&H000000FF" in content  # ASS BGR red
    assert "Dialogue:" in content


def test_crossfade_time_mapping():
    first = TimelineClip("a.mp4", start=0, duration=2)
    second = TimelineClip("b.mp4", start=2, duration=2)
    plan = _transition_plan([first, second], 0.5)
    assert plan[0]["duration"] == 0.5
    assert plan[0]["style"] == "fade"
    assert _map_time(1.0, [first, second], plan) == 1.0
    assert _map_time(2.0, [first, second], plan) == 1.5
    assert _map_time(3.5, [first, second], plan) == 3.0


def test_per_clip_transition_style():
    first = TimelineClip("a.mp4", start=0, duration=2)
    second = TimelineClip("b.mp4", start=2, duration=2,
                          transition=0.8, transition_style="wipeleft")
    plan = _transition_plan([first, second], 0.5)
    assert plan[0]["duration"] == 0.8
    assert plan[0]["style"] == "wipeleft"


def test_crossfade_render(tmp_path):
    image = os.path.abspath("docs/screenshots/app_running.png")
    project = Project(
        name="crossfade",
        settings={"width": 320, "height": 568, "fps": 15,
                  "quality_preset": "Draft", "crossfade": 0.5},
        segments=[
            Segment(id=1, visual=Visual(type="image", file=image, start=0, end=2)),
            Segment(id=2, visual=Visual(type="image", file=image, start=0, end=2)),
        ],
    )
    timeline = Timeline.from_project(project)
    output = tmp_path / "crossfade.mp4"
    render_timeline(timeline, str(output), project.settings)
    assert output.exists()
    from core.ffmpeg_utils import probe
    duration = float(probe(str(output))["duration"])
    assert 3.0 < duration < 4.2


def test_render_overlay_and_caption(tmp_path):
    image = os.path.abspath("docs/screenshots/app_running.png")
    project = Project(
        name="editor",
        settings={"width": 320, "height": 568, "fps": 15,
                  "quality_preset": "Draft",
                  "caption_style": {"font_size": 40, "position": "bottom",
                                    "color": "#FFFFFF"}},
        segments=[Segment(id=1, visual=Visual(
            type="image", file=image, start=0, end=2))],
    )
    timeline = Timeline.from_project(project)
    overlay = TimelineClip(
        image, start=0.5, duration=0.8, track=1, media_type="image")
    overlay.opacity_keyframes = [
        {"time": 0.0, "value": 0.0}, {"time": 0.6, "value": 1.0}]
    overlay.position_keyframes = [
        {"time": 0.0, "x": 0, "y": 0}, {"time": 0.5, "x": 30, "y": 20}]
    overlay.scale_keyframes = [
        {"time": 0.0, "value": 1.0}, {"time": 0.5, "value": 1.3}]
    timeline.add(overlay)
    timeline.add(TimelineClip(
        "", start=0.2, duration=1.0, track=3,
        media_type="caption", role="caption", text="Editor caption"))
    output = tmp_path / "out.mp4"
    render_timeline(timeline, str(output), project.settings)
    assert output.exists()
    assert output.stat().st_size > 1000
