"""Tests for the story plan shared by narration and the agent."""
from core.ai.script import MockLLMProvider
from core.ai.story_plan import beat_for_segment, generate_story_plan
from core.project import Project, Segment, Visual


def _project():
    project = Project(name="plan", source_type="comic", source_files=[])
    for index in range(1, 7):
        project.add_segment(Segment(
            id=index,
            visual=Visual(type="image", file="x.jpg",
                          start=index * 5 - 5, end=index * 5),
            analysis=f"Beat {index}: the hero faces a new obstacle.",
            narration=""))
    return project


def test_story_plan_has_hook_arc_and_acts():
    project = _project()
    plan = generate_story_plan(project, MockLLMProvider())
    assert plan["hook"]
    assert plan["character_arc"]
    assert len(plan["acts"]) == 3
    assert plan["ending_question"]
    assert project.settings["story_plan"] == plan


def test_beat_falls_into_an_act():
    project = _project()
    generate_story_plan(project, MockLLMProvider())
    first = beat_for_segment(project, 0)
    last = beat_for_segment(project, 5)
    assert first["act"] == "Setup"
    assert last["act"] == "Payoff"
    assert first["purpose"]
