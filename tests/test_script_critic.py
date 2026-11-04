"""Tests for the professional script critic."""
from core.ai.script import MockLLMProvider
from core.ai.script_critic import critique_script
from core.project import Project, Segment, Visual


def test_critic_returns_issues():
    project = Project(segments=[
        Segment(id=1, visual=Visual(type="image", file="x.jpg"),
                analysis="A hero enters.", narration="The hero enters."),
    ])
    issues = critique_script(project, MockLLMProvider())
    assert issues[0]["segment"] == 1
    assert project.settings["script_critique"]["summary"]
