"""Tests for the story brief pass and analysis pass."""
import os

from core.ai.analysis import analyze_segments
from core.ai.script import MockLLMProvider, generate_story_outline, rewrite_segment_narration
from core.project import Audio, Project, Segment, Visual


def test_story_outline_saved_to_project():
    project = Project(name="outline-test")
    project.add_segment(Segment(
        id=1, visual=Visual(start=0.0, end=5.0),
        narration="", analysis="A hero enters an empty arena.", word_budget=12))
    outline = generate_story_outline(project, MockLLMProvider())
    assert "STORY GOAL:" in outline
    assert project.settings["story_outline"] == outline
    assert project.settings["story_goal"].startswith("A lone hero")


def test_rewrite_selected_segment_with_feedback():
    project = Project(name="rewrite-test")
    project.settings["story_outline"] = "STORY GOAL: Test."
    project.settings["script_approved"] = True
    project.add_segment(Segment(
        id=1, visual=Visual(start=0.0, end=5.0),
        narration="Old narration.", analysis="A hero enters.", word_budget=12,
        audio=Audio(file="old.wav")))
    count = rewrite_segment_narration(
        project, MockLLMProvider(), [1], "Use a more professional explanation.")
    assert count == 1
    assert project.segments[0].narration != "Old narration."
    assert project.segments[0].audio.file is None
    assert project.settings["script_approved"] is False


def test_analyze_segments_with_image():
    panel = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(name="analysis-test")
    project.add_segment(Segment(
        id=1, visual=Visual(type="image", file=panel, start=0.0, end=5.0),
        analysis="", word_budget=12))
    analyze_segments(project, MockLLMProvider())
    segment = project.segments[0]
    assert segment.analysis == "Mocked image analysis."
    assert segment.analysis_data["location"] == "Arena"
    assert segment.analysis_confidence == 0.8
    assert segment.characters == ["Hero"]
