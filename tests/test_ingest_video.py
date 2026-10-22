"""Tests for core/ingest_video.py with generated test video."""
import os
import pytest
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project, save_project, load_project
from core.ingest_video import ingest_video
from core.cache import get_cache_key, get_cached_result, set_cached_result

@pytest.fixture
def sample_video(tmp_path):
    video_path = str(tmp_path / "test_ingest.mp4")
    cmd = [
        "-f", "lavfi",
        "-i", "testsrc=size=320x240:rate=25:duration=5",
        "-f", "lavfi",
        "-i", "anullsrc=r=44100:cl=stereo:duration=5",
        "-c:v", "libx264",
        "-t", "5",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        video_path
    ]
    run_ffmpeg(cmd)
    return video_path

def test_ingest_video(sample_video):
    segments = ingest_video(sample_video, threshold=27.0, min_scene_len=1.0)
    assert len(segments) > 0
    assert segments[0]["visual"]["type"] == "clip"
    assert segments[0]["visual"]["start"] == 0.0
    assert segments[-1]["visual"]["end"] >= 4.9

def test_ingest_cache(sample_video, tmp_path):
    cache_dir = str(tmp_path / "cache")
    settings = {"threshold": 27.0, "min_scene_len": 1.5}
    cache_key = get_cache_key(sample_video, settings)

    cached = get_cached_result(cache_dir, cache_key)
    assert cached is None

    segments = ingest_video(sample_video, threshold=27.0, min_scene_len=1.5)
    set_cached_result(cache_dir, cache_key, segments)

    cached_again = get_cached_result(cache_dir, cache_key)
    assert cached_again == segments
