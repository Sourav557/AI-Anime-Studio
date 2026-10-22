"""Tests for shorts generation and scoring."""
import os
import pytest
from typing import List, Optional
from core.project import Project, Segment, Visual, Audio
from core.render.shorts import render_shorts
from core.ai.scoring import score_segments
from core.ai.base import LLMProvider

class MockProvider(LLMProvider):
    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        return "0.85"
    def generate_with_images(self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None) -> str:
        return "Mock image"

def test_shorts_render(tmp_path):
    video_path = str(tmp_path / "short_src.mp4")
    from core.ffmpeg_utils import run_ffmpeg
    cmd = [
        "-f", "lavfi",
        "-i", "testsrc=size=320x240:rate=25:duration=2",
        "-f", "lavfi",
        "-i", "anullsrc=r=44100:cl=stereo:duration=2",
        "-c:v", "libx264",
        "-t", "2",
        "-pix_fmt", "yuv420p",
        video_path
    ]
    run_ffmpeg(cmd)

    proj = Project(name="shorts_test")
    seg = Segment(id=1, visual=Visual(type="clip", file=video_path, start=0.0, end=2.0), hook_score=0.9)
    proj.add_segment(seg)

    out_dir = str(tmp_path / "shorts")
    files = render_shorts(proj, mode="highlights", count=1, output_dir=out_dir, llm_provider=MockProvider())
    assert len(files) > 0
    assert os.path.exists(files[0])
