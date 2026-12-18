"""Roll / slip / slide + keyframe lane core operations."""
from core.editor.edit_ops import roll_edit, slide_edit, slip_edit
from core.editor.keyframe_lane import (
    add_keyframe, adjacent_keyframe_time, delete_keyframe, interpolate,
    lane_rows, move_keyframe, set_keyframe_value)
from core.editor.model import Timeline, TimelineClip


def _three():
    timeline = Timeline()
    a = timeline.add(TimelineClip("a.mp4", 0, 4, in_point=1.0))
    b = timeline.add(TimelineClip("b.mp4", 4, 4, in_point=2.0))
    c = timeline.add(TimelineClip("c.mp4", 8, 4, in_point=0.5))
    return timeline, a, b, c


def test_roll_tail_moves_edit_point_only():
    timeline, a, b, c = _three()
    assert roll_edit(timeline, a.id, 1.0) == 1.0
    assert (a.duration, b.start, b.duration, b.in_point) == (5, 5, 3, 3.0)
    assert c.start == 8 and timeline.duration == 12


def test_roll_clamps_to_neighbor_and_source_head():
    timeline, a, b, _c = _three()
    # Cannot roll earlier than b's source head (in_point 2.0).
    assert roll_edit(timeline, a.id, -3.0) == -2.0
    assert b.in_point == 0.0
    timeline, a, b, _c = _three()
    assert roll_edit(timeline, a.id, 99.0) == 3.9  # b keeps 0.1s
    assert b.duration == 0.1 or abs(b.duration - 0.1) < 1e-9


def test_roll_head_and_gap_refusal():
    timeline, a, b, _c = _three()
    assert roll_edit(timeline, b.id, 1.0, edge="head") == 1.0
    assert (a.duration, b.start, b.duration, b.in_point) == (5, 5, 3, 3.0)
    timeline, a, b, _c = _three()
    b.start = 6  # gap: no shared edit point
    assert roll_edit(timeline, a.id, 1.0) == 0.0


def test_slip_moves_source_window_only():
    timeline, _a, b, _c = _three()
    assert slip_edit(timeline, b.id, 1.5) == 1.5
    assert (b.start, b.duration, b.in_point) == (4, 4, 3.5)
    assert slip_edit(timeline, b.id, -99.0) == -3.5  # in_point floor
    assert b.in_point == 0.0
    # With a probed source total the tail clamps too.
    assert slip_edit(timeline, b.id, 99.0, source_total=6.0) == 2.0
    assert b.in_point + b.duration == 6.0


def test_slide_neighbors_absorb():
    timeline, a, b, c = _three()
    assert slide_edit(timeline, b.id, 1.0) == 1.0
    assert (a.duration, b.start, b.duration, b.in_point) == (5, 5, 4, 2.0)
    assert (c.start, c.duration, c.in_point) == (9, 3, 1.5)
    assert timeline.duration == 12


def test_slide_clamps_and_gap_move():
    timeline, a, b, c = _three()
    assert slide_edit(timeline, b.id, 99.0) == 3.9
    timeline, a, b, c = _three()
    c.start = 14  # gap after b: slide right stops at c, a absorbs
    assert slide_edit(timeline, b.id, 99.0) == 6.0
    assert b.end == 14 and a.duration == 10 and c.start == 14


def test_keyframe_lane_add_move_delete_interpolate():
    clip = TimelineClip("a.mp4", 0, 4, opacity=0.8)
    add_keyframe(clip, "opacity", 0.0, 0.0)
    add_keyframe(clip, "opacity", 4.0, 1.0)
    assert interpolate(clip, "opacity", 2.0) == 0.5
    # Adding mid-way defaults to interpolated value (no jump).
    index = add_keyframe(clip, "opacity", 2.0)
    assert clip.opacity_keyframes[index]["value"] == 0.5
    index = move_keyframe(clip, "opacity", index, 3.0)
    assert clip.opacity_keyframes[index]["time"] == 3.0
    assert set_keyframe_value(clip, "opacity", index, 0.25)
    assert delete_keyframe(clip, "opacity", index)
    assert len(clip.opacity_keyframes) == 2
    rows = lane_rows(clip)
    assert [r["param"] for r in rows] == [
        "opacity", "scale", "rotation", "position", "volume"]
    assert adjacent_keyframe_time(clip, 0.0, +1) == 4.0
    assert adjacent_keyframe_time(clip, 4.0, -1) == 0.0
    assert adjacent_keyframe_time(clip, 4.0, +1) is None


def test_keyframe_lane_position_and_clamp():
    clip = TimelineClip("a.mp4", 0, 4, position_x=10, position_y=20)
    add_keyframe(clip, "position", 99.0)  # clamps to clip end
    assert clip.position_keyframes[0]["time"] == 4.0
    assert interpolate(clip, "position", 0.0) == (10.0, 20.0)
    add_keyframe(clip, "position", 0.0, (110.0, 220.0))
    assert interpolate(clip, "position", 2.0) == (60.0, 120.0)
