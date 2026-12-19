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
    # Two picture clips plus narration caption clips (recap captions
    # show the narration viewers hear, even without source dialogue).
    picture = [c for c in timeline.clips if c.role == "video"]
    captions = [c for c in timeline.clips if c.role == "caption"]
    assert len(picture) == 2
    assert captions and all(c.text for c in captions)
    assert timeline.duration == 9.0
