"""Multilingual narration prompt and voice selection."""
from core.ai.base import LLMProvider
from core.ai.script import generate_segment_narration
from core.audio.voice_catalog import language_code, language_name, voice_for_language
from core.project import Project, Segment, Visual


class CaptureProvider(LLMProvider):
    def __init__(self):
        self.prompts = []

    def generate_text(self, prompt, system_prompt=None):
        self.prompts.append(prompt)
        if "story" in (system_prompt or "").lower():
            return "continued"
        return "जी-यू ने दरवाज़ा खोला।"

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return "{}"


def test_language_names_and_voices():
    assert language_code("Hindi") == "hi"
    assert language_name("ja") == "Japanese"
    assert voice_for_language("Hindi")["locale"].startswith("hi")


def test_narration_prompt_requests_selected_language():
    project = Project(name="lang", source_type="comic", source_files=[])
    project.settings["language"] = "hi"
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="a.jpg", start=0, end=2),
        analysis="Ji-u opens a door.", word_budget=8)]
    provider = CaptureProvider()
    generate_segment_narration(project, provider)
    assert any("Hindi" in prompt for prompt in provider.prompts)
