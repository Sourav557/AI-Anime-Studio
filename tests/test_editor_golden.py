"""Golden-frame regression test for the editor renderer."""
import os
import shutil
import subprocess

import pytest

pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402

from core.editor.model import Timeline  # noqa: E402
from core.editor.render import render_timeline  # noqa: E402
from core.project import Project, Segment, Visual  # noqa: E402


def _ffmpeg():
    return shutil.which("ffmpeg")


def test_base_render_preserves_center_color(tmp_path):
    if not _ffmpeg():
        pytest.skip("ffmpeg not available")
    source = tmp_path / "source.png"
    image = Image.new("RGB", (64, 64), (20, 30, 200))
    draw = ImageDraw.Draw(image)
    draw.rectangle((16, 16, 48, 48), fill=(220, 20, 20))
    image.save(source)

    project = Project(
        settings={"width": 64, "height": 64, "fps": 10,
                  "quality_preset": "Draft"},
        segments=[Segment(id=1, visual=Visual(
            type="image", file=str(source), start=0, end=1))],
    )
    timeline = Timeline.from_project(project)
    output = tmp_path / "out.mp4"
    render_timeline(timeline, str(output), project.settings)

    frame = tmp_path / "frame.png"
    result = subprocess.run([
        _ffmpeg(), "-ss", "0.5", "-i", str(output),
        "-frames:v", "1", "-y", str(frame),
    ], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr[-500:]

    rendered = Image.open(frame).convert("RGB")
    center = rendered.getpixel((rendered.width // 2, rendered.height // 2))
    assert center[0] > 170
    assert center[0] > center[1] + 80
    assert center[0] > center[2] + 80
