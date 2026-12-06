from core.project import Project, Segment, Visual
from core.semantic import Beat, SemanticIndex, Shot
from core.editor.commands import ApplyPlan
from core.editor.model import Timeline
from core.semantic.plan import (
    AgentPlan, PlanStep, apply_plan, record_plan, undo_plan,
)
from core.semantic.protocol import narration_operation


def make_project():
    project = Project(name="plan", source_type="comic", source_files=[])
    project.segments = [
        Segment(id=1, visual=Visual(type="image", file="a.jpg"),
                narration="old one"),
        Segment(id=2, visual=Visual(type="image", file="b.jpg"),
                narration="old two"),
    ]
    return project


def make_plan():
    project = make_project()
    index = SemanticIndex()
    index.add_shot(Shot("shot_1", 0, 1))
    index.add_shot(Shot("shot_2", 1, 2))
    index.beats = [Beat("b1", ["shot_1"]), Beat("b2", ["shot_2"])]
    plan = AgentPlan(intent="rewrite both beats")
    for beat, text in (("b1", "new one"), ("b2", "new two")):
        plan.steps.append(PlanStep(narration_operation(
            project, index, beat, text, provider="edge")))
    return project, plan


def test_plan_preview_and_selective_apply():
    project, plan = make_plan()
    assert plan.total_cost == 0
    assert len(plan.preview_lines()) == 4
    plan.steps[1].selected = False
    result = apply_plan(project, plan)
    assert project.segments[0].narration == "new one"
    assert project.segments[1].narration == "old two"
    assert len(result.applied) == 1
    assert len(result.skipped) == 1


def test_undo_plan_restores_every_applied_step():
    project, plan = make_plan()
    apply_plan(project, plan)
    assert project.segments[1].narration == "new two"
    undo_plan(project, plan)
    assert project.segments[0].narration == "old one"
    assert project.segments[1].narration == "old two"


def test_apply_specific_step_ids():
    project, plan = make_plan()
    second = plan.steps[1].operation.id
    result = apply_plan(project, plan, [second])
    assert result.applied == [second]
    assert project.segments[0].narration == "old one"
    assert project.segments[1].narration == "new two"


def test_plan_is_recorded_on_project():
    project, plan = make_plan()
    record_plan(project, plan)
    assert project.settings["agent_plans"][0]["intent"] == "rewrite both beats"

def test_apply_plan_command_is_undoable():
    project, plan = make_plan()
    command = ApplyPlan(plan, project)
    command.execute(Timeline())
    assert project.segments[0].narration == "new one"
    command.undo(Timeline())
    assert project.segments[0].narration == "old one"


def test_short_plan_uses_callback():
    from core.semantic.protocol import short_operation
    project, plan = make_plan()
    plan.steps = [PlanStep(short_operation("beat_1"))]
    calls = []
    result = apply_plan(
        project, plan, short_callback=lambda beat: calls.append(beat))
    assert calls == ["beat_1"]
    assert result.applied


def test_reframe_plan_undo_restores_effects():
    from core.semantic.protocol import reframe_operation
    project, plan = make_plan()
    plan.steps = [PlanStep(reframe_operation("shot_1", "9:16"))]
    timeline = Timeline()
    command = ApplyPlan(plan, project)
    command.execute(timeline)
    assert project.segments[0].analysis_data["effects"]["crop_box"]
    command.undo(timeline)
    assert "crop_box" not in project.segments[0].analysis_data.get(
        "effects", {})
