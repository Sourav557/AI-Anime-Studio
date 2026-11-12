"""Tests for the Assemble preview audio mix."""
import os

from core.editor.model import Timeline
from core.editor.preview import render_preview_audio
from core.ffmpeg_utils import probe
from core.project import Project, Segment, Visual, Audio


def test_preview_audio_mix(tmp_path):
    audio = os.path.abspath("samples/audio/segment_1.wav")
    project = Project(segments=[Segment(
        id=1,
        visual=Visual(type="image", file=os.path.abspath(
            "docs/screenshots/app_running.png"), start=0, end=3),
        audio=Audio(file=audio, duration=1.5),
    )])
    timeline = Timeline.from_project(project)
    output = tmp_path / "preview.wav"
    render_preview_audio(timeline, 0.5, 1.4, str(output))
    info = probe(str(output))
    assert info["duration"] > 0.5
    assert info["has_audio"]
