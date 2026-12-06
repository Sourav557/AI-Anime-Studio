from core.project import Project, Segment, Visual
from core.semantic import Beat, Entity, SemanticIndex, Shot
from core.semantic.protocol import (
    reframe_operation,
    apply_operation, narration_operation,
)


def make_index():
    index = SemanticIndex()
    index.add_entity(Entity("kael", "Kael"))
    index.add_shot(Shot("shot_1", 0.0, 2.0, ["kael"], "enters"))
    index.beats.append(Beat("b1", ["shot_1"], "entrance", "tension"))
    return index


def make_project():
    project = Project(name="op", source_type="comic", source_files=[])
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="p.jpg", start=0, end=2),
        narration="old")]
    return project


def test_operation_preview_and_cost():
    op = narration_operation(
        make_project(), make_index(), "b1", "new line",
        provider="openai", cost_per_million_chars=15.0)
    assert op.affected == ["1"]
    assert op.confidence == 1.0
    assert op.cost.billable is True
    assert op.cost.amount > 0
    assert "new line" in "\n".join(op.preview_lines())


def test_apply_and_inverse():
    project = make_project()
    op = narration_operation(project, make_index(), "b1", "new line")
    apply_operation(project, op)
    assert project.segments[0].narration == "new line"
    assert project.segments[0].voice_outdated is True
    apply_operation(project, op.inverse())
    assert project.segments[0].narration == "old"


def test_local_operation_has_no_metered_cost():
    op = narration_operation(
        make_project(), make_index(), "b1", "local", provider="edge")
    assert op.cost.billable is False
    assert "no metered cost" in op.cost.label()


def test_reframe_operation_persists_to_timeline():
    from core.editor.model import Timeline
    project = make_project()
    op = reframe_operation("shot_1", "9:16")
    apply_operation(project, op)
    assert project.segments[0].analysis_data["effects"]["crop_box"] == [
        0.21875, 0.0, 0.5625, 1.0]
    timeline = Timeline.from_project(project)
    clip = [item for item in timeline.clips if item.role == "video"][0]
    assert clip.effects["crop_box"] == [0.21875, 0.0, 0.5625, 1.0]
    apply_operation(project, op.inverse())
    assert project.segments[0].analysis_data["effects"]["crop_box"] is None
