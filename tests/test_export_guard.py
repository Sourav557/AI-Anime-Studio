import os

import pytest

from core.editor.model import Timeline, TimelineClip
from core.editor.render import (
    _claim_output, _release_output, render_timeline,
)
from core.ffmpeg_utils import probe


def test_duplicate_output_is_rejected(tmp_path):
    output = str(tmp_path / "export.mp4")
    key = _claim_output(output)
    try:
        with pytest.raises(RuntimeError):
            _claim_output(output)
    finally:
        _release_output(key)


def test_export_contains_audio(tmp_path):
    image = os.path.abspath("acceptance/pilot_5.png")
    audio = os.path.abspath("samples/audio/segment_1.wav")
    if not (os.path.exists(image) and os.path.exists(audio)):
        pytest.skip("export fixtures missing")
    timeline = Timeline(clips=[
        TimelineClip(source_path=image, start=0.0, duration=1.0, media_type="image"),
        TimelineClip(source_path=audio, start=0.0, duration=1.0, track=2,
                     media_type="audio", role="audio"),
    ])
    output = str(tmp_path / "with_audio.mp4")
    render_timeline(timeline, output, {
        "width": 160, "height": 284, "fps": 10, "crf": 40,
        "quality_preset": "Draft", "caption_mode": "off"})
    info = probe(output)
    assert info["has_audio"] is True
    assert info["duration"] > 0.5
    assert os.path.getsize(output) < 2_000_000


