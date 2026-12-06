import os
import subprocess

from core.ai.model_registry import GenerationRecord, record_generation
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project
from core.trust.embed import embed_disclosure


def test_embed_disclosure_into_mp4(tmp_path):
    media = str(tmp_path / "clip.mp4")
    run_ffmpeg([
        "-f", "lavfi", "-i", "color=c=black:s=160x160:d=1",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-y", media])
    project = Project(name="embedded", source_type="comic", source_files=[])
    record_generation(project, GenerationRecord(
        task="tts", model_id="edge-tts", model_version="service",
        prompt="hello", output="a.wav", license="Microsoft service"))
    embed_disclosure(project, media)
    output = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format_tags=title,comment,description", "-of", "default=nw=1",
         media], capture_output=True, text=True, check=True)
    assert "embedded" in output.stdout
    assert "AI" in output.stdout
