"""Tests for structured scene fact extraction."""
from core.ai.scene_facts import facts_for_segment, generate_scene_facts
from core.ai.script import MockLLMProvider
from core.project import Project, Segment, Visual


def test_scene_facts_are_stored():
    project = Project(segments=[
        Segment(id=1, visual=Visual(type="image", file="x.jpg"),
                analysis="A hero enters the arena.", narration="The hero enters."),
    ])
    assert generate_scene_facts(project, MockLLMProvider()) == 1
    facts = project.segments[0].analysis_data["scene_facts"]
    assert facts["characters"] == ["Hero"]
    assert "action" in facts_for_segment(project.segments[0])
