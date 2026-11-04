"""Tests for structured story bible generation."""
from core.ai.script import MockLLMProvider
from core.ai.story_bible import default_story_bible, generate_story_bible, story_bible_text
from core.project import Project, Segment, Visual


def _project():
    return Project(name="bible", segments=[
        Segment(id=1, visual=Visual(type="image", file="x.jpg"), analysis="A hero enters."),
    ])


def test_generate_story_bible_from_json():
    project = _project()
    bible = generate_story_bible(project, MockLLMProvider())
    assert bible["premise"] == "A lone hero faces the arena."
    assert bible["characters"][0]["name"] == "Hero"
    assert "PREMISE:" in story_bible_text(project)


def test_default_bible_is_usable_without_model():
    project = Project(name="empty")
    bible = default_story_bible(project)
    assert bible["premise"] == "empty"
    assert "AUDIENCE:" in story_bible_text(project)
