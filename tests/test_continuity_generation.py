import pytest

from core.ai.base import LLMProvider
from core.ai.script import generate_segment_narration
from core.project import Project, Segment, Visual


class CaptureProvider(LLMProvider):
    def __init__(self, narration="Kael enters the arena."):
        self.narration = narration
        self.prompts = []

    def generate_text(self, prompt, system_prompt=None):
        self.prompts.append(prompt)
        if "story continuity assistant" in (system_prompt or ""):
            return "Kael entered the arena."
        return self.narration

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return self.generate_text(prompt, system_prompt)


class Memory:
    def __init__(self, blocked=None):
        self.blocked = blocked or []

    def context(self):
        return {
            "series": "Arena",
            "characters": ["Kael"],
            "prior_episodes": [{"name": "ep0", "summary": "Kael arrived."}],
            "continuity": ["Kael carries the sealed blade."],
            "blocked_terms": self.blocked,
        }


def make_project():
    project = Project(name="ep1")
    project.segments = [Segment(
        id=1, analysis="Kael enters", narration="",
        visual=Visual(type="image", file="a.jpg", start=0, end=2))]
    return project


def test_series_context_is_injected():
    provider = CaptureProvider()
    generate_segment_narration(make_project(), provider, Memory())
    assert any("SERIES CONTINUITY" in prompt for prompt in provider.prompts)
    assert any("sealed blade" in prompt for prompt in provider.prompts)


def test_blocked_spoiler_is_rejected():
    provider = CaptureProvider(narration="The secret is revealed.")
    with pytest.raises(RuntimeError):
        generate_segment_narration(
            make_project(), provider, Memory(blocked=["secret"]))
