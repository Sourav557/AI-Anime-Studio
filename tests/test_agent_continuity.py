"""Tests for multi-episode continuity checks."""
from core.agent.continuity import check_continuity
from core.agent.memory import SeriesMemory
from core.editor.model import Timeline, TimelineClip
from core.project import Project


def test_continuity_finds_spoiler_unknowns_and_gaps(tmp_path):
    path = tmp_path / "episode.json"
    memory = SeriesMemory.load(str(path), None)
    memory.data["series"] = "Test Series"
    memory.data["characters"] = ["Kael"]
    memory.data["spoiler_terms"] = ["hidden king"]
    memory.data["episodes"] = [{"name": "episode 1", "summary": "old"}]
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 2,
                              name="hidden king"))
    timeline.add(TimelineClip("samples/test.mp4", 5, 1, name="later"))
    coverage = {"characters": ["Kael", "Mira"]}
    project = Project(name="episode 1")
    result = check_continuity(project, coverage, memory, timeline)
    codes = {issue["code"] for issue in result["issues"]}
    assert "unknown_characters" in codes
    assert "duplicate_episode" in codes
    assert "spoiler_leak" in codes
    assert "timeline_gaps" in codes
