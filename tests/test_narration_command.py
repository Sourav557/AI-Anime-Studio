from core.editor.commands import SetNarration
from core.editor.model import Timeline
from core.project import Project, Segment


def test_set_narration_applies_and_undoes():
    project = Project(name="x", source_type="comic", source_files=[])
    project.segments = [Segment(id=1, narration="old")]
    timeline = Timeline()
    command = SetNarration(["1"], {"1": "old"}, "new", project=project)
    command.execute(timeline)
    assert project.segments[0].narration == "new"
    command.undo(timeline)
    assert project.segments[0].narration == "old"
