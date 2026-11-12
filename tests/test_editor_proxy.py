"""Tests for Assemble proxy media."""
import os

from core.editor.proxy import build_proxy, proxy_path
from core.ffmpeg_utils import run_ffmpeg


def test_proxy_generation(tmp_path):
    source = tmp_path / "clip.mp4"
    run_ffmpeg([
        "-f", "lavfi", "-i", "color=c=blue:s=320x568:d=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(source)])
    project = tmp_path / "project.json"
    path = proxy_path(str(project), str(source))
    assert path.endswith(".mp4")
    result = build_proxy(str(project), str(source))
    assert os.path.exists(result)
    assert os.path.getsize(result) > 1000
