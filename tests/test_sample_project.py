"""Sample project must be a complete, openable project."""
from core.editor.model import Timeline
from core.project import load_project
from core.sample_project import create_sample_project


def test_sample_project_is_openable(tmp_path):
    path = create_sample_project(str(tmp_path / "Sample Recap.json"))
    project = load_project(path)
    assert project.name == "Sample Recap"
    assert project.settings["sample_project"] is True
    assert len(project.segments) == 2
    assert all(segment.visual.type == "image" for segment in project.segments)
    assert all(segment.narration for segment in project.segments)
    timeline = Timeline.from_project(project)
    assert len(timeline.clips) == 2
    assert timeline.duration == 9.0
