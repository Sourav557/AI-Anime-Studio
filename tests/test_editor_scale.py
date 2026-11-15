"""Scale and endurance checks for the native timeline."""
import time

from core.editor.commands import AddClip, UndoStack
from core.editor.model import Timeline, TimelineClip
from core.editor.render import flatten_sequences


def _clip(index, track=0, media_type="image", role="video", **kwargs):
    return TimelineClip(
        "docs/screenshots/app_running.png",
        start=index * 3.0, duration=3.0, track=track,
        media_type=media_type, role=role, **kwargs)


def test_one_hour_timeline_roundtrip():
    timeline = Timeline(name="Soak")
    for index in range(1200):
        timeline.add(_clip(index))
    for index in range(60):
        timeline.add(_clip(index * 20, track=1,
                           position_x=20, position_y=20, scale=0.3))
    for index in range(60):
        timeline.add(_clip(index * 20, track=3,
                           media_type="caption", role="caption",
                           text=f"Caption {index}"))
    started = time.perf_counter()
    restored = Timeline.from_dict(timeline.to_dict())
    elapsed = time.perf_counter() - started
    assert len(restored.clips) == 1320
    assert max(clip.end for clip in restored.clips) >= 3600
    assert elapsed < 8.0


def test_nested_flatten_scale():
    children = {}
    for index in range(40):
        child = Timeline(name=f"Child {index}")
        for offset in range(20):
            child.add(_clip(offset))
        children[str(index)] = child.to_dict()
    parent = Timeline(name="Parent")
    for index in range(40):
        parent.add(TimelineClip(
            "", start=index * 60.0, duration=60.0, track=0,
            media_type="sequence", role="video", sequence_id=str(index)))
    started = time.perf_counter()
    flat = flatten_sequences(parent, children)
    elapsed = time.perf_counter() - started
    assert len(flat.clips) == 800
    assert elapsed < 6.0


def test_thousand_undo_redo_operations():
    timeline = Timeline(name="Undo soak")
    stack = UndoStack(limit=2000)
    for index in range(500):
        stack.do(AddClip(_clip(index)), timeline)
    assert len(timeline.clips) == 500
    started = time.perf_counter()
    for _ in range(500):
        stack.undo(timeline)
    for _ in range(500):
        stack.redo(timeline)
    elapsed = time.perf_counter() - started
    assert len(timeline.clips) == 500
    assert elapsed < 4.0
