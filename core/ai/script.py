"""Script generation module using LLM providers and prompt templates."""
import logging
import os
import re
from typing import Any, Dict, List, Optional

from core.ai.base import LLMProvider
from core.perception.characters import character_summary
from core.project import Audio, Project
from core.ai.story_bible import story_bible_text
from core.ai.scene_facts import facts_for_segment

logger = logging.getLogger(__name__)

_META_MARKERS = (
    "/workspace", "script.txt", "i will read", "i'll read",
    "as an ai", "here is the narration", "rewrite it to be under",
)


def _clean_narration(text: str) -> str:
    """Strip code fences and meta/system text from model output."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:text)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    text = text.replace("\ufffd", "...").replace("\u2022", "")
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"\s*\(\s*\d+\s*words?\s*\)\s*$", "", text, flags=re.I)
    lines = []
    for line in text.splitlines():
        if any(marker in line.lower() for marker in _META_MARKERS):
            continue
        lines.append(line.strip())
    return " ".join(line for line in lines if line).strip()


def _invalid_narration(text: str) -> bool:
    lower = text.lower()
    return not text or any(marker in lower for marker in _META_MARKERS)

class MockLLMProvider(LLMProvider):
    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        system = (system_prompt or "").lower()
        if "senior recap video editor" in system:
            return (
                '{"summary": "Mock plan: add a short opening title.", '
                '"message": "The mock provider added one safe timeline edit.", '
                '"steps": [{"tool": "add_title", "args": '
                '{"text": "Recap Copilot", "start": 0.6, '
                '"duration": 2.4, "preset": "minimal_top"}}]}'
            )
        if "story planner" in system:
            return (
                '{"hook": "A sealed choice opens the story.", '
                '"character_arc": "The hero moves from watching to choosing.", '
                '"acts": [{"name": "Setup", "purpose": "Establish the goal.", '
                '"beats": [1, 2]}, {"name": "Escalation", '
                '"purpose": "Raise the cost.", "beats": [3, 4]}, '
                '{"name": "Payoff", "purpose": "Force the choice.", '
                '"beats": [5, 6]}], '
                '"ending_question": "What will the choice cost?"}'
            )
        if "story bible" in system:
            return (
                '{"premise": "A lone hero faces the arena.", '
                '"audience": "Anime recap viewers", "tone": "Cinematic and tense", '
                '"pov": "Third person, present tense", '
                '"characters": [{"name": "Hero", "role": "protagonist", '
                '"goal": "survive", "conflict": "hidden power"}], '
                '"relationships": ["Hero and rival are opposites"], '
                '"terminology": ["Arena"], "continuity": ["The hero entered the arena"], '
                '"banned_phrases": ["in this video"]}'
            )
        if "scene fact" in system:
            return (
                '{"action": "The hero enters the arena.", "characters": ["Hero"], '
                '"intent": "survive", "conflict": "a hidden opponent", '
                '"turn": "the hero commits", "emotion": "determination", '
                '"location": "Arena", "continuity": ["The hero arrived"], '
                '"importance": 0.7}'
            )
        if "recap script editor" in system:
            return (
                '{"summary": "The draft is clear but needs sharper causality.", '
                '"issues": [{"segment": 1, "severity": "warning", '
                '"issue": "The opening is generic.", '
                '"fix": "Start with the arena threat."}]}'
            )
        if "story editor" in system:
            return (
                "STORY GOAL: A lone hero faces the arena and discovers the cost of winning.\n"
                "STORY OUTLINE:\n"
                "- Act 1: The hero enters the arena and reads the crowd.\n"
                "- Act 2: The first exchange reveals a hidden power.\n"
                "- Act 3: The hero commits to the fight.\n"
                "- Ending hook: A stronger opponent watches from the shadows."
            )
        if "story continuity" in system:
            return "Previously, the hero arrived at the arena."
        return "The hero steps forward into the unknown arena, ready for intense battle."

    def generate_with_images(self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None) -> str:
        return (
            '{"summary": "Mocked image analysis.", "characters": ["Hero"], '
            '"action": "The hero enters.", "location": "Arena", '
            '"emotion": "Determined", "importance": 0.7, "confidence": 0.8}')

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4o",
    "omniroute": "auto/vision",
    "openrouter": "openrouter/auto",
    "native": "native",
    "deepseek": "deepseek-chat",
    "gemini": "gemini-3.8-flash",
    "ollama": "qwen2.5vl:7b",
    "mock": "mock",
}


def get_provider(
    provider_name: str,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> LLMProvider:
    name = str(provider_name or "ollama").lower()
    if name == "mock":
        return MockLLMProvider()
    elif name == "anthropic":
        from core.ai.anthropic_provider import AnthropicProvider
        return AnthropicProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["anthropic"])
    elif name == "openai":
        from core.ai.openai_provider import OpenAIProvider
        return OpenAIProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["openai"],
            base_url=base_url)
    elif name in ("omniroute", "openai-compatible", "openai_compatible"):
        from core.ai.openai_provider import OpenAIProvider
        return OpenAIProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["omniroute"],
            base_url=base_url or "http://localhost:20128/v1",
        )
    elif name == "native":
        from core.ai.native_provider import NativeEditorProvider
        return NativeEditorProvider()
    elif name == "openrouter":
        from core.ai.openai_provider import OpenAIProvider
        return OpenAIProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["openrouter"],
            base_url=base_url or "https://openrouter.ai/api/v1",
        )
    elif name == "deepseek":
        from core.ai.deepseek_provider import DeepSeekProvider
        return DeepSeekProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["deepseek"],
            base_url=base_url)
    elif name == "gemini":
        from core.ai.gemini_provider import GeminiProvider
        return GeminiProvider(
            api_key=api_key, model=model or DEFAULT_MODELS["gemini"],
            base_url=base_url)
    elif name == "ollama":
        from core.ai.ollama_provider import OllamaProvider
        return OllamaProvider(model=model or DEFAULT_MODELS["ollama"])
    else:
        raise ValueError(f"Unknown LLM provider: {provider_name}")

def prompt_path(filename: str) -> str:
    """Resolve prompts/ relative to the app root, not the CWD, so the
    frozen app works when launched from any folder."""
    roots = [
        os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))),
        os.getcwd(),
    ]
    for root in roots:
        candidate = os.path.join(root, "prompts", filename)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(roots[0], "prompts", filename)


def load_prompt_template(filename: str) -> str:
    path = prompt_path(filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Prompt template not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def generate_story_outline(project: Project, provider: LLMProvider) -> str:
    """Build the story spine that narration must follow, before writing segments."""
    if not project.segments:
        raise ValueError("No segments. Ingest and analyze the source first.")
    template = load_prompt_template("story_outline.txt")
    beats = "\n".join(
        f"{index}. [{seg.visual.start:.1f}-{seg.visual.end:.1f}s] "
        f"{seg.analysis or 'No analysis yet.'}"
        for index, seg in enumerate(project.segments, start=1)
    )
    target_seconds = sum(
        max(0.0, seg.visual.end - seg.visual.start) for seg in project.segments)
    prompt = template.format(
        story_goal=project.settings.get("description") or project.name,
        audience=project.settings.get("audience", "General anime fans"),
        tone=project.settings.get("tone", "Energetic, cinematic recap"),
        target_minutes=max(1, round(target_seconds / 60)),
        cast=f"{project.cast or 'Not specified'} | {character_summary(project)}",
        story_bible=story_bible_text(project),
        beats=beats,
    )
    outline = provider.generate_text(
        prompt, system_prompt="You are a story editor for a recap channel.").strip()
    project.settings["story_outline"] = outline
    first = next((line for line in outline.splitlines() if line.upper().startswith("STORY GOAL:")), "")
    if first:
        project.settings["story_goal"] = first.split(":", 1)[1].strip()
    return outline


def generate_segment_narration(
    project: Project,
    provider: LLMProvider,
    memory=None,
    project_path: str = "",
) -> Project:
    """Generate narration for each segment and update story_so_far.

    When series memory is available, prior-episode continuity is injected into
    every prompt and blocked spoiler terms are rejected.
    """
    narration_template = load_prompt_template("narration.txt")
    update_template = load_prompt_template("story_update.txt")

    from core.ai.story_plan import beat_for_segment
    if memory is None:
        try:
            from core.agent.memory import SeriesMemory
            memory = SeriesMemory.load(project_path or None, project)
        except Exception:
            memory = None
    continuity_text = ""
    blocked = []
    if memory is not None:
        context = memory.context()
        continuity_text = (
            "SERIES CONTINUITY:\n"
            f"Series: {context.get('series', '')}\n"
            f"Known characters: {', '.join(context.get('characters', [])) or 'none'}\n"
            f"Continuity facts: {' | '.join(context.get('continuity', [])) or 'none'}\n"
            f"Prior episodes: {' | '.join(item.get('summary', '') for item in context.get('prior_episodes', [])) or 'none'}")
        blocked = [term.lower() for term in context.get("blocked_terms", [])]

    for index, seg in enumerate(project.segments):
        duration = seg.visual.end - seg.visual.start
        if duration <= 0:
            duration = max(2.0, len(seg.dialogue) * 1.5)

        word_budget = seg.word_budget or int(duration * 2.5)
        max_words = int(word_budget * 1.2)

        dialogue_str = "\n".join([f"[{d.start}s - {d.end}s]: {d.text}" for d in seg.dialogue]) or "None"
        cast_str = str(project.cast) if project.cast else "None specified"
        story_so_far = project.story_so_far or "Beginning of the episode."
        story_beat = beat_for_segment(project, index)
        recent_narration = " | ".join(
            item.narration for item in project.segments
            if item.narration and item.id != seg.id) or "None"

        from core.audio.voice_catalog import language_name
        narration_language = language_name(
            str(project.settings.get("language", "en")))
        prompt = narration_template.format(
            language=narration_language,
            word_budget=word_budget,
            max_words=max_words,
            story_outline=project.settings.get("story_outline") or "No story brief generated yet.",
            story_bible=story_bible_text(project),
            scene_facts=facts_for_segment(seg) or "No structured facts yet.",
            story_so_far=story_so_far,
            recent_narration=recent_narration,
            story_beat=story_beat["act"],
            act_purpose=story_beat["purpose"],
            character_arc=story_beat["character_arc"],
            ending_question=story_beat["ending_question"],
            cast=cast_str,
            characters=", ".join(seg.characters) or "Not identified",
            analysis=seg.analysis or "Visual scene clip.",
            dialogue=dialogue_str
        )
        if continuity_text:
            prompt = f"{prompt}\n\n{continuity_text}"

        logger.info(f"Generating narration for segment {seg.id} (budget: {word_budget} words)")
        try:
            narration = _clean_narration(
                provider.generate_text(
                    prompt, system_prompt="You are an expert anime recap narrator."))
            if _invalid_narration(narration) or len(narration.split()) > max_words:
                retry_prompt = (
                    f"{prompt}\n\nYour previous reply was invalid or too long. "
                    f"Return only spoken narration under {max_words} words. "
                    "Do not mention files, paths, tools, or instructions.")
                narration = _clean_narration(provider.generate_text(
                    retry_prompt,
                    system_prompt="You are an expert anime recap narrator. Reply with narration only."))
            if _invalid_narration(narration):
                raise RuntimeError(
                    f"Model returned non-narration text for segment {seg.id}: {narration[:120]}")
            words = narration.split()
            if len(words) > max_words:
                narration = " ".join(words[:max_words]).rstrip(" ,;:")
            leaked = [term for term in blocked
                      if term and term in narration.lower()]
            if leaked:
                raise RuntimeError(
                    f"Spoiler terms leaked into segment {seg.id}: {leaked}")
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


def rewrite_segment_narration(
    project: Project,
    provider: LLMProvider,
    segment_ids: List[int],
    feedback: str,
) -> int:
    """Rewrite selected segments with explicit user feedback."""
    targets = [seg for seg in project.segments if seg.id in set(segment_ids)]
    if not targets:
        raise ValueError("No matching segments to rewrite.")
    template = load_prompt_template("rewrite.txt")
    for seg in targets:
        word_budget = max(5, int(seg.word_budget or 15))
        prompt = template.format(
            feedback=feedback.strip() or "Make the narration clearer and more professional.",
            word_budget=word_budget,
            max_words=int(word_budget * 1.2),
            story_outline=project.settings.get("story_outline") or "No story brief yet.",
            analysis=seg.analysis or "No visual analysis.",
            narration=seg.narration or "No current narration.",
        )
        try:
            rewritten = provider.generate_text(
                prompt, system_prompt="You are a professional recap script editor.")
        except Exception as exc:
            raise RuntimeError(f"Failed to rewrite segment {seg.id}: {exc}") from exc
        seg.narration = rewritten.strip()
        seg.user_edited = True
        seg.audio = Audio()
    project.settings["script_approved"] = False
    return len(targets)
