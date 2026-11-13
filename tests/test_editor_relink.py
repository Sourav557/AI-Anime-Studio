"""Tests for missing-media relinking."""
import os

from core.editor.model import Timeline, TimelineClip
from core.editor.relink import apply_mapping, build_mapping, missing_files


def test_missing_and_relink(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    existing = media / "clip.mp4"
    existing.write_bytes(b"x")
    timeline = Timeline()
    clip = TimelineClip("old/clip.mp4", start=0, duration=1)
    clip.linked_audio = "old/audio.wav"
    clip.angles = ["old/clip.mp4", "old/other.mp4"]
    timeline.add(clip)

    missing = missing_files(timeline)
    assert "old/clip.mp4" in missing
    assert "old/audio.wav" in missing
    assert "old/other.mp4" in missing

    audio = media / "audio.wav"
    audio.write_bytes(b"x")
    mapping = build_mapping(missing, str(media))
    assert mapping["old/clip.mp4"] == str(existing)
    assert mapping["old/audio.wav"] == str(audio)
    assert "old/other.mp4" not in mapping

    changed = apply_mapping(timeline, mapping)
    assert changed == 2
    assert clip.source_path == str(existing)
    assert clip.linked_audio == str(audio)
    assert clip.angles[0] == str(existing)
    assert missing_files(timeline) == ["old/other.mp4"]
