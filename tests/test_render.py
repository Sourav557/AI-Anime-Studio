"""Tests for core/render/long_video.py."""
import os
import pytest
from core.project import Project, Segment, Visual, Audio
from core.ffmpeg_utils import run_ffmpeg, probe
from core.render.long_video import render_long_video

@pytest.fixture
def sample_render_env(tmp_path):
    video_path = str(tmp_path / "render_src.mp4")
    cmd = [
        "-f", "lavfi",
        "-i", "testsrc=size=320x240:rate=25:duration=2",
        "-f", "lavfi",
        "-i", "anullsrc=r=44100:cl=stereo:duration=2",
        "-c:v", "libx264",
        "-t", "2",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        video_path
    ]
    run_ffmpeg(cmd)

    audio_path = str(tmp_path / "render_audio.wav")
    cmd_audio = [
        "-f", "lavfi",
        "-i", "sine=f=500:b=4:duration=2",
        "-t", "2",
        audio_path
    ]
    run_ffmpeg(cmd_audio)

    proj = Project(name="render_test")
    seg = Segment(
        id=1,
        visual=Visual(type="clip", file=video_path, start=0.0, end=2.0),
        audio=Audio(file=audio_path, duration=2.0),
        narration="Test narration audio."
    )
    proj.add_segment(seg)
    return proj, str(tmp_path / "out.mp4")

def test_render_project_video_uses_comic_renderer(monkeypatch):
    from main import _render_project_video
    project = Project(name="comic-render")
    project.source_type = "comic"
    project.segments = [Segment(id=1, visual=Visual(type="image", file="page.jpg"))]
    calls = []
    monkeypatch.setattr("main.render_comic_video", lambda p, out: calls.append("comic"))
    monkeypatch.setattr("main.render_long_video", lambda p, out: calls.append("long"))
    _render_project_video(project, "out.mp4")
    assert calls == ["comic"]


def test_render_long_video(sample_render_env):
    proj, out_path = sample_render_env
    render_long_video(proj, out_path)
    assert os.path.exists(out_path)
    info = probe(out_path)
    assert info["duration"] >= 1.9
    assert info["width"] == 1920
    assert info["height"] == 1080
