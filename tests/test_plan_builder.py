import pytest

from core.project import Project, Segment, Visual
from core.semantic import Beat, Entity, SemanticIndex, Shot
from core.semantic.planner import build_plan


def make_data():
    project = Project(name="plan", source_type="comic", source_files=[])
    project.segments = [
        Segment(id=1, visual=Visual(type="image", file="a.jpg"),
                narration="old"),
        Segment(id=2, visual=Visual(type="image", file="b.jpg"),
                narration="old"),
    ]
    index = SemanticIndex()
    index.add_entity(Entity("kael", "Kael"))
    index.add_shot(Shot("shot_1", 0, 1, ["kael"]))
    index.add_shot(Shot("shot_2", 1, 2, []))
    index.beats = [Beat("beat_1", ["shot_1"]), Beat("beat_2", ["shot_2"])]
    return project, index


def test_build_plan_for_specific_beat():
    project, index = make_data()
    plan = build_plan(
        project, index, 'replace narration in beat_2 with "new line"')
    assert len(plan.steps) == 1
    assert plan.steps[0].operation.target == "beat_2"
    assert plan.steps[0].operation.after == {"2": "new line"}


def test_build_plan_for_entity():
    project, index = make_data()
    plan = build_plan(
        project, index, 'rewrite narration for Kael with "hero line"')
    assert len(plan.steps) == 1
    assert plan.steps[0].operation.target == "beat_1"


def test_missing_text_raises():
    project, index = make_data()
    with pytest.raises(ValueError):
        build_plan(project, index, "replace narration in beat_2")


def test_multiple_beats():
    project, index = make_data()
    plan = build_plan(
        project, index,
        'replace narration in beat_1 and beat_2 with "same line"')
    assert len(plan.steps) == 2
    assert {step.operation.target for step in plan.steps} == {
        "beat_1", "beat_2"}


def test_all_beats():
    project, index = make_data()
    plan = build_plan(
        project, index, 'rewrite narration for all beats with "line"')
    assert len(plan.steps) == 2


def test_short_intent():
    project, index = make_data()
    plan = build_plan(project, index, 'short from beat_2')
    assert len(plan.steps) == 1
    assert plan.steps[0].operation.kind == "render_short"
    assert plan.steps[0].operation.target == "beat_2"


def test_reframe_intent():
    project, index = make_data()
    plan = build_plan(project, index, 'reframe beat_2 as 9:16')
    assert len(plan.steps) == 1
    assert plan.steps[0].operation.kind == "reframe"
    assert plan.steps[0].operation.after["aspect"] == "9:16"


class FakeTranslator:
    def generate_text(self, prompt, system_prompt=None):
        return "HI " + prompt.split("Narration:\n")[-1].strip()

    def generate_with_images(self, *args, **kwargs):
        raise NotImplementedError


def test_translate_intent():
    project, index = make_data()
    plan = build_plan(
        project, index, 'translate beat_1 to Hindi',
        translator=FakeTranslator())
    assert len(plan.steps) == 1
    assert plan.steps[0].operation.kind == "translate_narration"
    assert plan.steps[0].operation.after == {"1": "HI old"}
