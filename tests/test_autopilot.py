"""Tests for the deterministic Auto Edit pass."""
from core.agent.autopilot import auto_edit
from core.agent.skills import skill_brief
from core.editor.model import Timeline, TimelineClip
from core.project import Project, Segment, Visual


def _timeline():
    timeline = Timeline()
    timeline.add(TimelineClip(
        source_path="a.png", start=0.0, duration=4.0, track=0,
        media_type="image", role="video"))
    timeline.add(TimelineClip(
        source_path="b.png", start=6.0, duration=4.0, track=0,
        media_type="image", role="video"))
    timeline.add(TimelineClip(
        source_path="a.wav", start=0.0, duration=3.2, track=2,
        media_type="audio", role="audio", audio_bus="dialogue"))
    timeline.add(TimelineClip(
        source_path="b.wav", start=6.0, duration=3.2, track=2,
        media_type="audio", role="audio", audio_bus="dialogue"))
    return timeline


def _project():
    project = Project(name="t", source_type="comic", source_files=[])
    project.segments = [
        Segment(
            id=1, visual=Visual(type="image", file="a.png", start=0, end=4),
            narration="The hero steps into the ruined city."),
        Segment(
            id=2, visual=Visual(type="image", file="b.png", start=4, end=8),
            narration="A sealed gate answers with a warning."),
    ]
    return project


def test_auto_edit_closes_gap_and_attaches_narration():
    edited = auto_edit(_timeline(), _project())
    videos = sorted(
        (clip for clip in edited.clips if clip.role == "video"),
        key=lambda clip: clip.start)
    assert videos[0].name != "Cold open"
    assert abs(videos[1].start - videos[0].end) < 0.001
    voices = sorted(
        (clip for clip in edited.clips if clip.role == "audio"),
        key=lambda clip: clip.start)
    assert voices[0].start == videos[0].start
    assert voices[1].start <= videos[1].start
    assert any(clip.name == "Auto hook" for clip in edited.clips)
    assert any(clip.name == "Auto caption" for clip in edited.clips)


def test_auto_edit_sets_fill_and_transitions():
    edited = auto_edit(_timeline(), _project())
    videos = [clip for clip in edited.clips if clip.role == "video"]
    assert videos[1].transition == 0.16


def test_skill_brief_covers_core_craft():
    brief = skill_brief().lower()
    for term in ("hook", "j-cut", "l-cut", "180-degree", "captions"):
        assert term in brief


def test_auto_edit_is_idempotent():
    first = auto_edit(_timeline(), _project())
    second = auto_edit(first, _project())
    assert len(second.clips) == len(first.clips)
    assert abs(second.duration - first.duration) < 0.001
    assert sum(1 for clip in second.clips if clip.name == "Cold open") == 0


def test_auto_edit_has_no_narration_gaps():
    edited = auto_edit(_timeline(), _project())
    voices = sorted(
        (clip for clip in edited.clips if clip.role == "audio"),
        key=lambda clip: clip.start)
    gaps = [b.start - a.end for a, b in zip(voices, voices[1:])
            if b.start - a.end > 0.05]
    assert gaps == []
