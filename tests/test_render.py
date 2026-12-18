"""Tests for core/render/long_video.py."""
import json
import os
import subprocess
import pytest
from core.project import Project, Segment, Visual, Audio
from core.ffmpeg_utils import run_ffmpeg, probe
from core.render.long_video import render_comic_video, render_long_video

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

def test_render_comic_video_with_captions(tmp_path):
    from PIL import Image
    image_path = str(tmp_path / "panel.jpg")
    Image.new("RGB", (300, 220), (30, 80, 120)).save(image_path)
    project = Project(name="comic-captions")
    project.source_type = "comic"
    project.segments = [
        Segment(
            id=1,
            visual=Visual(type="image", file=image_path),
            narration="The hero steps into the arena.",
            audio=Audio(file=os.path.abspath("samples/audio/segment_1.wav"), duration=1.0),
        )
    ]
    project.settings.update({
        "width": 320, "height": 180, "comic_title_card": False,
        "comic_captions": True, "comic_ambient_bed": False,
    })
    output = str(tmp_path / "comic.mp4")
    render_comic_video(project, output)
    info = probe(output)
    assert info["width"] == 320
    assert info["height"] == 180
    probe_json = json.loads(subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", output],
        capture_output=True, text=True, check=True).stdout)
    assert probe_json["streams"][0]["pix_fmt"] == "yuv420p"


def test_render_project_video_uses_comic_renderer(monkeypatch):
    from main import _render_project_video
    project = Project(name="comic-render")
    project.source_type = "comic"
    project.segments = [Segment(id=1, visual=Visual(type="image", file="page.jpg"))]
    calls = []

    def fake_comic(p, out, **_kw):
        calls.append("comic")
        with open(out, "wb") as handle:
            handle.write(b"fake-mp4")

    monkeypatch.setattr(
        "core.pipeline.render.render_comic_video", fake_comic)
    monkeypatch.setattr(
        "core.pipeline.render.render_long_video",
        lambda p, out, **_kw: calls.append("long"))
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
