"""Tests for coverage, story blueprint and rhythm planning."""
from core.agent.coverage import build_blueprint, build_coverage, build_rhythm
from core.editor.model import Timeline, TimelineClip
from core.project import Project


def _timeline():
    timeline = Timeline()
    for index in range(6):
        timeline.add(TimelineClip(
            "samples/test.mp4", start=index * 4, duration=4,
            name=f"shot {index + 1}"))
    return timeline


def test_coverage_maps_each_visual_clip():
    coverage = build_coverage(Project(name="coverage"), _timeline())
    assert len(coverage["beats"]) == 6
    assert coverage["visual_clips"] == 6
    assert coverage["beats"][0]["beat_id"] == "b1"


def test_blueprint_has_five_sections_and_allocates_time():
    coverage = build_coverage(Project(name="blueprint"), _timeline())
    blueprint = build_blueprint(
        coverage, {"pacing": "fast"}, target_duration=60)
    names = [section["name"] for section in blueprint["sections"]]
    assert names == ["hook", "setup", "rising", "climax", "resolution"]
    assert abs(sum(section["seconds"]
                   for section in blueprint["sections"]) - 60) < 0.1


def test_rhythm_uses_pacing_and_bpm():
    coverage = build_coverage(Project(name="rhythm"), _timeline())
    blueprint = build_blueprint(coverage, {"pacing": "fast"}, 60)
    rhythm = build_rhythm({"pacing": "fast", "bpm": 120}, blueprint)
    assert rhythm["bpm"] == 120
    assert rhythm["target_cut_interval"] == 1.6
    assert rhythm["beat_interval"] == 0.5
    assert rhythm["music_ducking"] is True
