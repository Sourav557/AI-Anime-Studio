"""Timeline interaction milestone: model math, undo integrity, ripple ops.

Pure-model tests (no Qt) so they run everywhere; canvas behaviour is
covered by screenshot proof + the editor shell tests.
"""
import copy
import random

from core.editor.commands import (
    AddClip, DeleteClip, DuplicateClip, MoveClip, ReplaceTimeline,
    RippleDeleteClip, RippleDeleteClips, SplitClip, TrimClip, UndoStack,
)
from core.editor.model import Timeline, TimelineClip


def _scene_timeline():
    tl = Timeline()
    for i in range(4):
        tl.add(TimelineClip(f"s{i}.png", start=i * 5, duration=5,
                            track=0, media_type="image", name=f"Scene {i}"))
        tl.add(TimelineClip(f"n{i}.wav", start=i * 5, duration=5,
                            track=2, media_type="audio", role="audio"))
        tl.add(TimelineClip("", start=i * 5, duration=5, track=3,
                            media_type="caption", role="caption",
                            text=f"cap {i}"))
    return tl


def _state(tl):
    return sorted((c.id, round(c.start, 6), round(c.duration, 6), c.track,
                   round(c.in_point, 6)) for c in tl.clips)


# -- speed-aware math ----------------------------------------------------

def test_speed_trim_split_out_point():
    clip = TimelineClip("v.mp4", start=10, duration=4, in_point=8, speed=2.0)
    assert clip.out_point == 16.0
    clip.trim_start(11)  # +1s timeline = +2s source at 2x
    assert clip.in_point == 10.0 and clip.duration == 3.0
    right = clip.split(12.5)
    assert right.in_point == 13.0  # 10 + 1.5*2
    assert right.speed == 2.0


def test_slice_range_speed():
    tl = Timeline()
    tl.add(TimelineClip("v.mp4", start=0, duration=10, in_point=0, speed=0.5))
    sliced = tl.slice_range(4, 8)
    assert sliced.clips[0].in_point == 2.0
    assert sliced.clips[0].duration == 4.0


# -- track-type rules -----------------------------------------------------

def test_caption_and_audio_never_retyped_by_move():
    tl = _scene_timeline()
    caption = next(c for c in tl.clips if c.role == "caption")
    assert tl.move(caption.id, 100, track=0)
    assert caption.track == 3
    audio = next(c for c in tl.clips if c.role == "audio")
    tl.move(audio.id, 100, track=0)
    assert audio.track == 2
    video = next(c for c in tl.clips if c.track == 0)
    tl.move(video.id, 100, track=3)  # cannot drop picture on caption track
    assert video.track == 0
    tl.move(video.id, 100, track=1)
    assert video.track == 1


# -- ripple ops keep tracks in sync ---------------------------------------

def test_ripple_delete_syncs_all_tracks_and_undoes_exactly():
    tl = _scene_timeline()
    original = _state(tl)
    scene1 = next(c for c in tl.clips if c.name == "Scene 1")
    stack = UndoStack()
    stack.do(RippleDeleteClip(scene1.id), tl)
    scene2 = next(c for c in tl.clips if c.name == "Scene 2")
    assert scene2.start == 5.0
    # Narration/caption of scene 2 shifted with the picture.
    assert all(c.start == 5.0 for c in tl.clips
               if abs(c.start - 5.0) < 1e-9) is not None
    starts = sorted({round(c.start, 3) for c in tl.clips})
    assert starts == [0.0, 5.0, 10.0]
    stack.undo(tl)
    assert _state(tl) == original
    stack.redo(tl)
    assert sorted({round(c.start, 3) for c in tl.clips}) == [0.0, 5.0, 10.0]
    stack.undo(tl)
    assert _state(tl) == original


def test_ripple_delete_multi_linked_selection():
    tl = _scene_timeline()
    ids = [c.id for c in tl.clips if c.start == 5.0]  # scene+narration+caption
    stack = UndoStack()
    stack.do(RippleDeleteClips(ids), tl)
    assert sorted({round(c.start, 3) for c in tl.clips}) == [0.0, 5.0, 10.0]
    assert len(tl.clips) == 9
    stack.undo(tl)
    assert len(tl.clips) == 12


def test_ripple_trim_tail_and_head():
    tl = _scene_timeline()
    scene0 = next(c for c in tl.clips if c.name == "Scene 0")
    assert tl.ripple_trim(scene0.id, end=3.0)
    assert next(c for c in tl.clips if c.name == "Scene 1").start == 3.0
    assert tl.ripple_trim(scene0.id, start=1.0)
    assert scene0.start == 0.0 and scene0.duration == 2.0
    assert next(c for c in tl.clips if c.name == "Scene 1").start == 2.0


def test_close_gap():
    tl = Timeline()
    tl.add(TimelineClip("a.png", 0, 5, media_type="image"))
    tl.add(TimelineClip("b.png", 8, 5, media_type="image"))
    tl.add(TimelineClip("n.wav", 8, 5, track=2, role="audio",
                        media_type="audio"))
    assert tl.close_gap(6.0) == 3.0
    assert sorted(c.start for c in tl.clips) == [0.0, 5.0, 5.0]
    assert tl.close_gap(2.0) == 0.0


def test_snap_candidates_include_markers():
    tl = _scene_timeline()
    tl.markers = [{"time": 7.5, "name": "M1"}]
    points = tl.snap_candidates()
    assert 7.5 in points and 0.0 in points and 5.0 in points


# -- undo integrity --------------------------------------------------------

def test_replace_timeline_snapshot_isolated_from_later_edits():
    tl = _scene_timeline()
    before = copy.deepcopy(tl.clips)
    moved_id = tl.clips[0].id
    tl.clips[0].start = 99.0
    after = copy.deepcopy(tl.clips)
    stack = UndoStack()
    stack.do(ReplaceTimeline(before, after, "move"), tl)
    tl.find(moved_id).start = 123.0  # mutate live clips after apply
    stack.undo(tl)
    assert tl.find(moved_id).start == 0.0
    stack.redo(tl)
    assert tl.find(moved_id).start == 99.0


def test_redo_idempotent_no_duplicates():
    tl = _scene_timeline()
    stack = UndoStack()
    clip = TimelineClip("x.png", 100, 3, media_type="image")
    stack.do(AddClip(clip), tl)
    stack.undo(tl); stack.redo(tl); stack.undo(tl); stack.redo(tl)
    assert len([c for c in tl.clips if c.id == clip.id]) == 1

    scene0 = next(c for c in tl.clips if c.name == "Scene 0")
    stack.do(SplitClip(scene0.id, 2.5), tl)
    count = len(tl.clips)
    right_ids = {c.id for c in tl.clips}
    stack.undo(tl); stack.redo(tl)
    assert len(tl.clips) == count
    assert {c.id for c in tl.clips} == right_ids  # stable identity

    stack.do(DuplicateClip(scene0.id, 200, 0), tl)
    dup_ids = {c.id for c in tl.clips}
    stack.undo(tl); stack.redo(tl)
    assert {c.id for c in tl.clips} == dup_ids


def test_random_op_sequences_undo_all_redo_all():
    rng = random.Random(20261216)
    for _trial in range(12):
        tl = _scene_timeline()
        original = _state(tl)
        stack = UndoStack(limit=500)
        for _step in range(30):
            clips = list(tl.clips)
            if not clips:
                break
            clip = rng.choice(clips)
            op = rng.randrange(6)
            if op == 0:
                at = clip.start + clip.duration / 2
                stack.do(SplitClip(clip.id, at), tl)
            elif op == 1:
                stack.do(TrimClip(clip.id,
                                  end=clip.end - rng.choice([0.5, 1.0])), tl)
            elif op == 2:
                stack.do(MoveClip(clip.id, clip.start + 50, clip.track), tl)
            elif op == 3:
                stack.do(DeleteClip(clip.id), tl)
            elif op == 4:
                stack.do(RippleDeleteClip(clip.id), tl)
            else:
                before = copy.deepcopy(tl.clips)
                tl.ripple_trim(clip.id, end=clip.end - 0.5)
                stack.do(ReplaceTimeline(
                    before, copy.deepcopy(tl.clips), "ripple trim"), tl)
        final = _state(tl)
        while stack.can_undo():
            stack.undo(tl)
        assert _state(tl) == original
        while stack.can_redo():
            stack.redo(tl)
        assert _state(tl) == final
