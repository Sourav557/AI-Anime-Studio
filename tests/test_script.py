"""Tests for core/ai/script.py using mocked / recorded responses."""
import pytest
from typing import List, Optional
from core.project import Project, Segment, Visual, Dialogue
from core.ai.base import LLMProvider
from core.ai.script import generate_segment_narration

class MockLLMProvider(LLMProvider):
    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        if "story continuity" in (system_prompt or ""):
            return "Previously, the hero arrived."
        return "The hero steps forward into the unknown arena, ready for battle."

    def generate_with_images(self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None) -> str:
        return "Mocked image analysis."

def test_generate_segment_narration():
    proj = Project(name="test_script")
    seg = Segment(id=1, visual=Visual(start=0.0, end=5.0), word_budget=12)
    seg.dialogue.append(Dialogue(start=1.0, end=2.0, text="Let's go!"))
    proj.add_segment(seg)

    provider = MockLLMProvider()
    updated_proj = generate_segment_narration(proj, provider)

    assert updated_proj.segments[0].narration != ""
    assert updated_proj.story_so_far == "Previously, the hero arrived."
    words = updated_proj.segments[0].narration.split()
    assert len(words) > 0
