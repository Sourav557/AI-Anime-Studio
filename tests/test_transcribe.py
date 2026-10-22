"""Tests for core/transcribe.py."""
import os
import pytest
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project, Segment, Visual, Dialogue
from core.transcribe import transcribe_video, attach_dialogue_to_segments
from core.cache import get_cache_key, get_cached_result, set_cached_result

@pytest.fixture
def sample_video_with_audio(tmp_path):
    video_path = str(tmp_path / "test_audio.mp4")
    # Generate 3 seconds video with sine wave tone audio
    cmd = [
        "-f", "lavfi",
        "-i", "testsrc=size=320x240:rate=25:duration=3",
        "-f", "lavfi",
        "-i", "sine=f=440:b=4:duration=3",
        "-c:v", "libx264",
        "-t", "3",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        video_path
    ]
    run_ffmpeg(cmd)
    return video_path

def test_transcribe_no_audio(tmp_path):
    video_path = str(tmp_path / "no_audio.mp4")
    cmd = [
        "-f", "lavfi",
        "-i", "testsrc=size=320x240:rate=25:duration=2",
        "-c:v", "libx264",
        "-t", "2",
        "-pix_fmt", "yuv420p",
        video_path
    ]
    run_ffmpeg(cmd)
    dialogues = transcribe_video(video_path)
    assert dialogues == []

def test_attach_dialogue():
    seg1 = Segment(id=1, visual=Visual(start=0.0, end=2.0))
    seg2 = Segment(id=2, visual=Visual(start=2.0, end=4.0))
    segments = [seg1, seg2]

    dialogues = [
        {"start": 0.5, "end": 1.0, "text": "Hello"},
        {"start": 2.5, "end": 3.0, "text": "World"}
    ]

    attach_dialogue_to_segments(segments, dialogues)
    assert len(seg1.dialogue) == 1
    assert seg1.dialogue[0].text == "Hello"
    assert len(seg2.dialogue) == 1
    assert seg2.dialogue[0].text == "World"
