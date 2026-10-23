"""Tests for the story brief pass and analysis pass."""
import os

from core.ai.analysis import analyze_segments
from core.ai.script import MockLLMProvider, generate_story_outline
from core.project import Project, Segment, Visual


def test_story_outline_saved_to_project():
    project = Project(name="outline-test")
    project.add_segment(Segment(
        id=1, visual=Visual(start=0.0, end=5.0),
        narration="", analysis="A hero enters an empty arena.", word_budget=12))
    outline = generate_story_outline(project, MockLLMProvider())
    assert "STORY GOAL:" in outline
    assert project.settings["story_outline"] == outline
    assert project.settings["story_goal"].startswith("A lone hero")


def test_analyze_segments_with_image():
    panel = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(name="analysis-test")
    project.add_segment(Segment(
        id=1, visual=Visual(type="image", file=panel, start=0.0, end=5.0),
        analysis="", word_budget=12))
    analyze_segments(project, MockLLMProvider())
    assert project.segments[0].analysis == "Mocked image analysis."
