"""Tests for core/ffmpeg_utils.py using a generated tiny video."""
import os
import threading
import pytest
from core.ffmpeg_utils import probe, run_ffmpeg, FFmpegError

@pytest.fixture
def sample_video(tmp_path):
    """Generate a tiny 2-second test video using ffmpeg."""
    video_path = str(tmp_path / "test_sample.mp4")
    # Generate 2 seconds, 320x240, 25 fps, color test source with silence audio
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
    assert os.path.exists(video_path)
    return video_path

def test_probe(sample_video):
    info = probe(sample_video)
    assert info["width"] == 320
    assert info["height"] == 240
    assert abs(info["fps"] - 25.0) < 0.1
    assert info["has_audio"] is True
    assert info["duration"] >= 1.9

def test_run_ffmpeg_progress(sample_video, tmp_path):
    output_path = str(tmp_path / "output.mp4")
    progress_values = []

    def on_prog(p):
        progress_values.append(p)

    cmd = [
        "-i", sample_video,
        "-c", "copy",
        output_path
    ]
    run_ffmpeg(cmd, on_progress=on_prog)
    assert os.path.exists(output_path)
    assert len(progress_values) > 0

def test_run_ffmpeg_cancel(sample_video, tmp_path):
    output_path = str(tmp_path / "output_cancel.mp4")
    cancel_event = threading.Event()
    cancel_event.set() # Cancel immediately

    cmd = [
        "-i", sample_video,
        "-c", "copy",
        output_path
    ]
    with pytest.raises(FFmpegError):
        run_ffmpeg(cmd, cancel_event=cancel_event)
