"""Tests for speech-bubble dialogue extraction."""
from core.ai.dialogue_extract import extract_panel_dialogues
from core.project import Project, Segment, Visual


class FakeVision:
    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return '{"lines":[{"speaker":"Ji-u","text":"This game sucks!"}]}'


def test_extract_dialogue_from_panel():
    project = Project(name="dialogue", source_type="comic", source_files=[])
    segment = Segment(
        id=1, visual=Visual(type="image", file="panel.jpg", start=0, end=5))
    project.add_segment(segment)
    assert extract_panel_dialogues(project, FakeVision()) == 1
    assert segment.dialogue[0].text == "This game sucks!"
