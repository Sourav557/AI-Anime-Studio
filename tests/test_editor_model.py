"""Tests for the native Assemble timeline model and commands."""
from core.editor.commands import (
    DeleteClip, DuplicateClip, RippleDeleteClip, SplitClip, TrimClip, UndoStack,
)
from core.editor.storage import (
    crashed_session, load_timeline, mark_session_clean,
    mark_session_started, recovery_candidates, save_timeline,
)
from core.editor.model import Timeline, TimelineClip


def _timeline():
    timeline = Timeline()
    timeline.add(TimelineClip("a.mp4", start=0, duration=10, in_point=2))
    return timeline


def test_split_and_trim():
    timeline = _timeline()
    clip = timeline.clips[0]
    right = timeline.split(clip.id, 4)
    assert right is not None
    assert round(clip.duration, 2) == 4
    assert round(right.duration, 2) == 6
    timeline.trim(clip.id, start=1, end=3)
    assert round(clip.start, 2) == 1
    assert round(clip.duration, 2) == 2


def test_delete_and_undo():
    timeline = _timeline()
    clip = timeline.clips[0]
    stack = UndoStack()
    stack.do(DeleteClip(clip.id), timeline)
    assert timeline.clips == []
    stack.undo(timeline)
    assert len(timeline.clips) == 1


def test_split_undo():
    timeline = _timeline()
    clip = timeline.clips[0]
    stack = UndoStack()
    stack.do(SplitClip(clip.id, 5), timeline)
    assert len(timeline.clips) == 2
    stack.undo(timeline)
    assert len(timeline.clips) == 1
    assert round(timeline.clips[0].duration, 2) == 10


def test_project_audio_and_overlap_rules(tmp_path):
    from core.project import Project, Segment, Visual, Audio
    from core.editor.model import Timeline
    audio = tmp_path / "n.wav"
    audio.write_bytes(b"x")
    project = Project(segments=[
        Segment(id=1, visual=Visual(file="a.mp4", start=0, end=3),
                audio=Audio(file=str(audio), duration=3)),
        Segment(id=2, visual=Visual(file="b.mp4", start=0, end=3)),
    ])
    timeline = Timeline.from_project(project)
    assert len(timeline.clips) == 3
    assert timeline.clips[0].track == 0
    assert timeline.clips[2].track == 2
    assert timeline.clips[2].role == "audio"
    first = timeline.clips[0]
    second = timeline.clips[1]
    assert second.start == 3
    assert not timeline.move(first.id, 2.0)


def test_ripple_delete_shifts_later_clips():
    timeline = _timeline()
    first = timeline.clips[0]
    timeline.add(TimelineClip("b.mp4", start=10, duration=3))
    stack = UndoStack()
    stack.do(RippleDeleteClip(first.id), timeline)
    assert len(timeline.clips) == 1
    assert timeline.clips[0].start == 0
    stack.undo(timeline)
    assert len(timeline.clips) == 2
    assert timeline.clips[1].start == 10


def test_track_states_roundtrip(tmp_path):
    timeline = _timeline()
    timeline.muted_tracks = {2}
    timeline.hidden_tracks = {1}
    timeline.locked_tracks = {0}
    timeline.track_heights = {0: 64}
    timeline.markers = [
        {"time": 2.5, "name": "Hook", "color": "#ffd166"},
        {"time": 7.0, "name": "Reveal", "color": "#22d3ee"},
    ]
    project_path = tmp_path / "project.json"
    save_timeline(timeline, str(project_path))
    restored = load_timeline(str(project_path))
    assert restored.muted_tracks == {2}
    assert restored.hidden_tracks == {1}
    assert restored.locked_tracks == {0}
    assert restored.track_heights == {0: 64}
    assert [item["name"] for item in restored.markers] == ["Hook", "Reveal"]


def test_recovery_candidates_and_crash_marker(tmp_path):
    timeline = _timeline()
    project_path = tmp_path / "project.json"
    save_timeline(timeline, str(project_path), create_version=True)
    candidates = recovery_candidates(str(project_path))
    assert candidates
    assert any(item["label"] == "Latest autosave" for item in candidates)
    mark_session_started(str(project_path))
    assert crashed_session(str(project_path)) is not None
    mark_session_clean(str(project_path))
    assert crashed_session(str(project_path)) is None


def test_duplicate_and_autosave_roundtrip(tmp_path):
    timeline = _timeline()
    first = timeline.clips[0]
    stack = UndoStack()
    stack.do(DuplicateClip(first.id, 10, 0), timeline)
    assert len(timeline.clips) == 2
    project_path = tmp_path / "project.json"
    save_timeline(timeline, str(project_path))
    restored = load_timeline(str(project_path))
    assert len(restored.clips) == 2
    assert restored.clips[1].start == 10


def test_slice_range_rebases_and_trims():
    timeline = _timeline()
    sliced = timeline.slice_range(3, 8)
    assert len(sliced.clips) == 1
    clip = sliced.clips[0]
    assert round(clip.start, 2) == 0
    assert round(clip.duration, 2) == 5
    assert round(clip.in_point, 2) == 5
    assert timeline.clips[0].duration == 10


def test_slice_range_can_drop_captions():
    timeline = _timeline()
    timeline.add(TimelineClip(
        "", start=0, duration=10, track=3, role="caption",
        text="Hello", media_type="caption"))
    sliced = timeline.slice_range(0, 5, include_captions=False)
    assert all(clip.role != "caption" for clip in sliced.clips)


def test_trim_undo():
    timeline = _timeline()
    clip = timeline.clips[0]
    stack = UndoStack()
    stack.do(TrimClip(clip.id, end=6), timeline)
    assert round(clip.duration, 2) == 6
    stack.undo(timeline)
    assert round(clip.duration, 2) == 10
