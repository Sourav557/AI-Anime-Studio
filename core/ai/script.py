"""Script generation module using LLM providers and prompt templates."""
import logging
import os
from typing import Any, Dict, List, Optional

from core.ai.base import LLMProvider
from core.ai.anthropic_provider import AnthropicProvider
from core.ai.openai_provider import OpenAIProvider
from core.ai.ollama_provider import OllamaProvider
from core.project import Project

logger = logging.getLogger(__name__)

class MockLLMProvider(LLMProvider):
    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        if "story continuity" in (system_prompt or ""):
            return "Previously, the hero arrived at the arena."
        return "The hero steps forward into the unknown arena, ready for intense battle."

    def generate_with_images(self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None) -> str:
        return "Mocked image analysis."

def get_provider(provider_name: str, model: Optional[str] = None) -> LLMProvider:
    name = provider_name.lower()
    if name == "mock":
        return MockLLMProvider()
    elif name == "anthropic":
        return AnthropicProvider(model=model or "claude-3-5-sonnet-20241022")
    elif name == "openai":
        return OpenAIProvider(model=model or "gpt-4o")
    elif name == "ollama":
        return OllamaProvider(model=model or "llama3")
    else:
        raise ValueError(f"Unknown LLM provider: {provider_name}")

def load_prompt_template(filename: str) -> str:
    path = os.path.join("prompts", filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Prompt template not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def generate_segment_narration(
    project: Project,
    provider: LLMProvider
) -> Project:
    """Generate narration for each segment in the project and update story_so_far."""
    narration_template = load_prompt_template("narration.txt")
    update_template = load_prompt_template("story_update.txt")

    for seg in project.segments:
        duration = seg.visual.end - seg.visual.start
        if duration <= 0:
            duration = max(2.0, len(seg.dialogue) * 1.5)

        word_budget = seg.word_budget or int(duration * 2.5)
        max_words = int(word_budget * 1.2)

        dialogue_str = "\n".join([f"[{d.start}s - {d.end}s]: {d.text}" for d in seg.dialogue]) or "None"
        cast_str = str(project.cast) if project.cast else "None specified"
        story_so_far = project.story_so_far or "Beginning of the episode."

        prompt = narration_template.format(
            word_budget=word_budget,
            max_words=max_words,
            story_so_far=story_so_far,
            cast=cast_str,
            analysis=seg.analysis or "Visual scene clip.",
            dialogue=dialogue_str
        )

        logger.info(f"Generating narration for segment {seg.id} (budget: {word_budget} words)")
        try:
            narration = provider.generate_text(prompt, system_prompt="You are an expert anime recap narrator.")
            narration = narration.strip()
            seg.narration = narration
            seg.word_budget = word_budget

            update_prompt = update_template.format(
                story_so_far=project.story_so_far,
                narration=narration
            )
            updated_story = provider.generate_text(update_prompt, system_prompt="You are a story continuity assistant.")
            project.story_so_far = updated_story.strip()

        except Exception as e:
            raise RuntimeError(f"Failed to generate script for segment {seg.id}: {e}")

    return project
