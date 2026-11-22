"""Tests for the deterministic Auto Edit pass."""
from core.agent.autopilot import auto_edit
from core.agent.skills import skill_brief
from core.editor.model import Timeline, TimelineClip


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


def test_auto_edit_closes_gap_and_attaches_narration():
    edited = auto_edit(_timeline())
    videos = sorted(
        (clip for clip in edited.clips if clip.role == "video"),
        key=lambda clip: clip.start)
    assert videos[1].start == 4.0
    voices = sorted(
        (clip for clip in edited.clips if clip.role == "audio"),
        key=lambda clip: clip.start)
    assert voices[0].start == videos[0].start
    assert voices[1].start == videos[1].start
    assert any(clip.name == "Auto hook" for clip in edited.clips)


def test_auto_edit_sets_fill_and_transitions():
    edited = auto_edit(_timeline())
    videos = [clip for clip in edited.clips if clip.role == "video"]
    assert videos[0].transition == 0.22


def test_skill_brief_covers_core_craft():
    brief = skill_brief().lower()
    for term in ("hook", "j-cut", "l-cut", "180-degree", "captions"):
        assert term in brief
