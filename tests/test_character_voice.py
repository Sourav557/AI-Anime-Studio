"""Tests for per-character narration voice selection."""
from core.audio.voice_profile import profile_for_segment
from core.project import Project, Segment, Visual


def test_character_voice_overrides_base_profile():
    project = Project(name="voices", source_type="comic", source_files=[])
    project.settings["voice_profile"] = {
        "provider": "edge", "voice": "base-voice"}
    project.settings["character_voices"] = {
        "Ji-u": {"voice": "jiu-voice", "rate": "-2%"},
    }
    segment = Segment(
        id=1, visual=Visual(type="image", file="x.jpg", start=0, end=5),
        characters=["Ji-u"])
    profile = profile_for_segment(project, segment)
    assert profile["voice"] == "jiu-voice"
    assert profile["rate"] == "-2%"
    assert profile["provider"] == "edge"
