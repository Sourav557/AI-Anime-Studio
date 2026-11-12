"""Tests for keyframed audio volume."""
import os

from core.editor.audio_curve import (
    opacity_expression, position_expression, scale_expression,
    volume_expression,
)
from core.editor.model import Timeline
from core.editor.preview import render_preview_audio
from core.ffmpeg_utils import probe
from core.project import Project, Segment, Visual, Audio


def test_volume_expression_shape():
    expression = volume_expression(
        [{"time": 0, "value": 0.2}, {"time": 1, "value": 1.0}], 2.0)
    assert "if(lt(t,1.000)" in expression
    assert "0.200" in expression


def test_scale_expression_uses_output_frame_time():
    expression = scale_expression(
        [{"time": 0, "value": 1.0}, {"time": 1, "value": 1.5}], 2.0, 30)
    assert "on/30" in expression
    assert "1.500" in expression


def test_position_expression_allows_negative_values():
    expression = position_expression(
        [{"time": 0, "value": -20}, {"time": 1, "value": 20}], 2.0)
    assert "-20.000" in expression
    assert "lt(t,1.000)" in expression


def test_opacity_expression_uses_geq_time():
    expression = opacity_expression(
        [{"time": 0, "value": 0.0}, {"time": 1, "value": 1.0}], 2.0)
    assert "lt(T,1.000)" in expression


def test_keyframed_preview_audio(tmp_path):
    audio = os.path.abspath("samples/audio/segment_1.wav")
    project = Project(segments=[Segment(
        id=1,
        visual=Visual(type="image", file=os.path.abspath(
            "docs/screenshots/app_running.png"), start=0, end=3),
        audio=Audio(file=audio, duration=3.0),
    )])
    timeline = Timeline.from_project(project)
    timeline.clips[1].volume_keyframes = [
        {"time": 0.0, "value": 0.1},
        {"time": 1.0, "value": 1.0},
    ]
    output = tmp_path / "keyframed.wav"
    render_preview_audio(timeline, 0.0, 1.5, str(output))
    assert probe(str(output))["has_audio"]
