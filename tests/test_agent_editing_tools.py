"""Tests for match cut, montage and cutaway tools."""
from PIL import Image

from core.agent.tools import apply_patch
from core.editor.model import Timeline, TimelineClip


def _image(path, color):
    Image.new("RGB", (200, 300), color).save(path)
    return str(path)


def test_match_montage_and_cutaway(tmp_path):
    a = _image(tmp_path / "a.png", (30, 80, 120))
    b = _image(tmp_path / "b.png", (32, 82, 122))
    c = _image(tmp_path / "c.png", (200, 40, 40))
    timeline = Timeline()
    first = TimelineClip(source_path=a, start=0, duration=2, track=0,
                         media_type="image", role="video")
    second = TimelineClip(source_path=b, start=4, duration=3, track=0,
                          media_type="image", role="video")
    third = TimelineClip(source_path=c, start=8, duration=3, track=0,
                         media_type="image", role="video")
    timeline.add(first); timeline.add(second); timeline.add(third)
    result = apply_patch(timeline, [
        {"tool": "match_cut", "args": {
            "first_id": first.id, "second_id": second.id}},
        {"tool": "build_montage", "args": {
            "clip_ids": [first.id, second.id, third.id],
            "shot_seconds": 1.0}},
        {"tool": "select_cutaway", "args": {
            "folder": str(tmp_path), "at": 0.5, "duration": 0.8}},
    ])
    assert result.ok, result.errors
    assert any(clip.name == "Cutaway" for clip in result.timeline.clips)
    assert any(clip.effects.get("match_cut") for clip in result.timeline.clips)
