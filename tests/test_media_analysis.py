"""Tests for local face/beat/silence/music analysis."""
import wave

import numpy as np

from core.agent.media_analysis import (
    detect_bpm,
    detect_faces,
    detect_silence,
    pick_music,
)
from core.agent.tools import apply_patch
from core.editor.model import Timeline


def _wav(path, samples, rate=16000):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(
            (np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return str(path)


def test_detects_silence_intervals(tmp_path):
    rate = 16000
    tone = np.sin(2 * np.pi * 220 * np.arange(rate) / rate) * 0.3
    samples = np.concatenate([np.zeros(rate), tone, np.zeros(rate)])
    path = _wav(tmp_path / "silence.wav", samples, rate)
    intervals = detect_silence(path)
    assert intervals
    assert intervals[0][0] == 0.0


def test_detects_beat_grid(tmp_path):
    rate = 16000
    samples = np.zeros(rate * 4)
    for index in range(0, rate * 4, rate // 2):
        samples[index:index + 200] = 0.9
    path = _wav(tmp_path / "beats.wav", samples, rate)
    assert 100 <= detect_bpm(path) <= 140


def test_picks_music_file(tmp_path):
    path = _wav(tmp_path / "music.wav", np.zeros(32000))
    assert pick_music(str(tmp_path)) == path


def test_missing_face_returns_empty(tmp_path):
    from PIL import Image
    path = tmp_path / "plain.png"
    Image.new("RGB", (320, 240), (20, 60, 100)).save(path)
    assert detect_faces(str(path)) == []


def test_skin_tone_subject_is_detected(tmp_path):
    from PIL import Image, ImageDraw
    path = tmp_path / "portrait.png"
    image = Image.new("RGB", (320, 240), (20, 60, 100))
    ImageDraw.Draw(image).ellipse((100, 50, 220, 190), fill=(210, 160, 120))
    image.save(path)
    assert detect_faces(str(path))


def test_export_decision_marker():
    timeline = Timeline()
    result = apply_patch(timeline, [{
        "tool": "export_decision",
        "args": {"width": 1080, "height": 1920, "fps": 30},
    }])
    assert result.ok
    assert result.timeline.markers[0]["kind"] == "export"
