import pytest

from core.engine_v2 import (
    ClipSpec, CommandStack, TimelineSpec, move_clip, split_clip, trim_clip,
)


def sample():
    return TimelineSpec(clips=(
        ClipSpec("a", 0, 0.0, 5.0, source="a.mp4"),
        ClipSpec("b", 0, 5.0, 5.0, source="b.mp4"),
        ClipSpec("n", 2, 0.0, 10.0, role="audio"),
    ))


def test_duration_and_range():
    timeline = sample()
    assert timeline.duration == 10.0
    assert [clip.id for clip in timeline.range(4.0, 6.0)] == ["a", "b", "n"]


def test_trim_preserves_other_clips():
    timeline = trim_clip(sample(), "a", 1.0, 3.0)
    assert timeline.find("a").in_point == 1.0
    assert timeline.find("b").duration == 5.0


def test_move_changes_track_and_start():
    timeline = move_clip(sample(), "a", 1, 2.0)
    assert timeline.find("a").track == 1
    assert timeline.find("a").start == 2.0


def test_split_creates_two_clips():
    timeline = split_clip(sample(), "b", 7.5)
    left = timeline.find("b")
    right = timeline.find("b_b")
    assert left.duration == 2.5
    assert right.start == 7.5
    assert right.duration == 2.5


def test_undo_redo():
    stack = CommandStack(sample())
    stack.apply(trim_clip(stack.timeline, "a", 1.0, 2.0))
    assert stack.undo() is True
    assert stack.timeline.find("a").duration == 5.0
    assert stack.redo() is True
    assert stack.timeline.find("a").duration == 2.0


def test_invalid_split_raises():
    with pytest.raises(ValueError):
        split_clip(sample(), "a", 5.0)
