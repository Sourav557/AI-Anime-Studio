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


_STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "with",
    "is", "are", "as", "at", "by", "for", "their", "they", "it",
}


def _narration_tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z']+", (text or "").lower())
            if w not in _STOPWORDS}


def narration_similarity(a: str, b: str) -> float:
    """Token-overlap similarity in [0, 1]; 1.0 for identical lines."""
    ta, tb = _narration_tokens(a), _narration_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def _is_repeat(narration: str, previous: List[str]) -> bool:
    return any(narration_similarity(narration, old) >= 0.6
               for old in previous if old)


_BANNED_PHRASES = (
    "pivotal moment", "moment of revelation", "eyes locked",
    "vibrant characters", "dynamic scene", "tension fills",
    "in this panel", "in this scene", "we see", "the image shows",
    "cover art", "title card",
)
_DANGLING = {
    "as", "the", "a", "an", "and", "or", "but", "with", "to", "of",
    "unveiling", "revealing", "showing", "gripping", "holding",
    "looking", "staring", "ready", "about", "into", "toward", "towards",
}


def trim_to_complete(text: str, max_words: int) -> str:
    """Trim to budget at a clause boundary; never end mid-phrase."""
    words = (text or "").split()
    if len(words) > max_words:
        words = words[:max_words]
        # Prefer ending at the last sentence/clause boundary in range.
        joined = " ".join(words)
        cut = max(joined.rfind(". "), joined.rfind("! "),
                  joined.rfind("? "), joined.rfind(", "))
        if cut > len(joined) * 0.55:
            joined = joined[:cut + 1]
            words = joined.split()
    while words and words[-1].strip(".,;:!?").lower() in _DANGLING:
        words.pop()
    text = " ".join(words).rstrip(" ,;:")
    if text and not text.endswith((".", "!", "?")):
        text += "."
    return text


def check_narration_quality(text: str, seg=None, entries=None,
                            role: str = "") -> List[str]:
    """Professional-recap quality issues in one narration line."""
    issues = []
    low = (text or "").lower()
    if not text or len(text.split()) < 5:
        issues.append("too short/fragment")
    if re.search(r"\b(?:a|the|this|that) character\b", low):
        issues.append("generic 'character' instead of a name/descriptor")
    for phrase in _BANNED_PHRASES:
        if phrase in low:
            issues.append(f"banned generic/meta phrase: {phrase}")
    last = re.findall(r"[a-z']+", low)
    if last and last[-1] in _DANGLING:
        issues.append("ends mid-phrase")
    if role == "hook" and not any(
            mark in text for mark in ("?", "!", "But", "but")) and \
            len(text.split()) < 8:
        issues.append("hook too weak/short")
    return issues


_FALLBACK_OPENERS = (
    "Then,", "Next,", "Meanwhile,", "But now,", "Suddenly,",
    "Without warning,", "In that instant,", "And still,",
)


def _grounded_fallback(seg, index: int, max_words: int,
                       previous: List[str]) -> str:
    """Varied narration built from this panel's own analysis/dialogue.

    Used only when the model repeats an earlier line even after a
    stronger regeneration prompt (small local models do this often).
    """
    source = ""
    for dialogue in getattr(seg, "dialogue", []) or []:
        if dialogue.text.strip():
            source = dialogue.text.strip()
            break
    if not source:
        analysis = re.sub(r"\s+", " ", seg.analysis or "").strip()
        analysis = re.sub(
            r"^(certainly!?\s*)?(here'?s\s+)?(a\s+)?(detailed\s+)?"
            r"(description|panel description)[:\s-]*", "", analysis,
            flags=re.I)
        analysis = re.sub(
            r"^(in this (panel|image|scene),?\s*)?"
            r"(we see\s+|the panel (features|shows|depicts)\s+|"
            r"a close-up is shown of\s+|the image provided is\s+)?",
            "", analysis, flags=re.I)
        # First concrete sentence, skipping meta/credit sentences.
        for sentence in re.split(r"(?<=[.!?])\s+", analysis):
            low = sentence.lower()
            if len(sentence.split()) >= 5 and not any(
                    bad in low for bad in (
                        "title card", "credit", "description should",
                        "this panel", "the cover", "written in")):
                source = sentence
                break
        if not source and analysis:
            source = analysis
    source = source.strip(" .")
    if not source:
        source = "the story pushes into its next beat"
    opener = _FALLBACK_OPENERS[index % len(_FALLBACK_OPENERS)]
    words = f"{opener} {source[0].lower() + source[1:]}".split()
    text = " ".join(words[:max_words]).rstrip(" ,;:")
    if not text.endswith((".", "!", "?")):
        text += "."
    if _is_repeat(text, previous):
        # Last resort: rotate opener until it differs enough.
        for extra in _FALLBACK_OPENERS:
            candidate = f"{extra} {text.split(' ', 1)[-1]}" \
                if " " in text else text
            if not _is_repeat(candidate, previous):
                return candidate
    return text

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
    from core.ai.characters import (
        arc_role, descriptor_from_analysis, drop_nonstory_segments,
        entries_from_project, extract_names_from_text,
        fix_generic_character, match_character, wrong_names)
    dropped = drop_nonstory_segments(project)
    if dropped:
        logger.info("Dropped %s title/credit/cover segments", dropped)
    char_entries = entries_from_project(project)
    # Condensed playbook: full text would swamp small local models
    # (prompt processing ~10 tok/s on CPU). Rules that matter most:
    playbook = (
        "Hook first line (shocking turn/question), setup stakes, "
        "escalation with causal transitions (but/meanwhile), "
        "cliffhanger last line. Present tense, named characters, "
        "specific action/stakes, no panel description, no generic "
        "filler, complete spoken sentences, 140-160 wpm.")
    character_names = "; ".join(
        f"{e.name} ({e.descriptor})" if e.descriptor else e.name
        for e in char_entries) or "none supplied"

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

        # Pro pacing: 140-160 wpm, one beat per 4-7s. Floor the budget
        # so lines are full spoken sentences, not headline fragments;
        # voice duration re-times the segment afterwards.
        role = arc_role(index, len(project.segments))
        word_budget = max(int(seg.word_budget or duration * 2.5), 14)
        if role in ("hook", "cliffhanger", "hook+cliffhanger"):
            word_budget = max(word_budget, 16)
        word_budget = min(word_budget, 24)
        max_words = int(word_budget * 1.2)

        dialogue_str = "\n".join([f"[{d.start}s - {d.end}s]: {d.text}" for d in seg.dialogue]) or "None"
        cast_str = str(project.cast) if project.cast else "None specified"
        story_so_far = (project.story_so_far or "Beginning of the episode.")[:300]
        story_beat = beat_for_segment(project, index)
        # Only lines already written for earlier panels: these are the
        # ones a small model tends to copy verbatim for later panels.
        previous_lines = [item.narration for item in
                          project.segments[:index] if item.narration]
        recent_narration = " | ".join(previous_lines[-3:]) or "None"

        from core.audio.voice_catalog import language_name
        narration_language = language_name(
            str(project.settings.get("language", "en")))
        prompt = narration_template.format(
            language=narration_language,
            word_budget=word_budget,
            max_words=max_words,
            story_outline=(project.settings.get("story_outline") or "No story brief generated yet.")[:600],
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
            analysis=(seg.analysis or "Visual scene clip.")[:700],
            dialogue=dialogue_str,
            arc_role=role,
            character_names=character_names,
            recap_playbook=playbook,
        )
        matched = match_character(
            f"{seg.analysis} {dialogue_str} {seg.ocr_text}", char_entries)
        mentioned = extract_names_from_text(
            f"{dialogue_str} {seg.ocr_text}", char_entries)
        if matched and matched.name not in seg.characters:
            seg.characters = list(seg.characters) + [matched.name]
        if role in ("hook", "hook+cliffhanger"):
            prompt += (
                "\nHOOK LINE: open with a direct question or the "
                "premise twist (e.g. 'What do you desire?'), then the "
                "named character and the stakes. No description first.")
        if role in ("cliffhanger", "hook+cliffhanger"):
            prompt += (
                "\nCLIFFHANGER LINE: end on the unresolved threat, "
                "choice, or question. No summary or goodbye.")
        allowed_names = ([matched.name] if matched else []) + mentioned
        if allowed_names:
            prompt += (
                "\nNAME THIS CHARACTER: the person on screen is "
                f"{allowed_names[0]}. Use that name in the narration. "
                "Do not use any other bible name.")
        elif char_entries:
            prompt += (
                "\nThe person on screen is NOT in the character "
                "bible. Do NOT use any bible name ("
                + ", ".join(e.name for e in char_entries)
                + "); use a specific descriptor instead.")
        if continuity_text:
            prompt = f"{prompt}\n\n{continuity_text}"
        if previous_lines:
            banned = "\n".join(f'- "{line}"' for line in previous_lines[-4:])
            prompt = (
                f"{prompt}\n\nANTI-REPETITION (strict): the narration "
                "below was already spoken for earlier panels. Do NOT "
                "reuse these lines, their sentence openings, or their "
                "key images. This panel shows something different: "
                "name the specific action, object, or expression from "
                "THIS panel's scene analysis and dialogue.\n"
                f"Already spoken:\n{banned}")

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
            if _is_repeat(narration, previous_lines):
                # Small local models copy an earlier line for a new
                # panel. One stronger regeneration, then a grounded
                # fallback from this panel's own analysis/dialogue.
                logger.warning(
                    "Segment %s narration repeats an earlier line; "
                    "regenerating: %r", seg.id, narration)
                retry_prompt = (
                    f"{prompt}\n\nSTOP. Your last reply repeated "
                    f"narration already spoken: \"{narration}\". That "
                    "line is banned. Write a completely different "
                    "line about THIS panel only, using its specific "
                    f"action/object/expression, under {max_words} "
                    "words. Narration only.")
                narration = _clean_narration(provider.generate_text(
                    retry_prompt,
                    system_prompt="You are an expert anime recap narrator. Reply with narration only."))
                if (_invalid_narration(narration)
                        or _is_repeat(narration, previous_lines)):
                    narration = _grounded_fallback(
                        seg, index, max_words, previous_lines)
                    logger.warning(
                        "Segment %s still repeated; using grounded "
                        "fallback: %r", seg.id, narration)
            narration = trim_to_complete(narration, max_words)
            narration = fix_generic_character(
                narration, seg, char_entries)
            issues = check_narration_quality(
                narration, seg, char_entries, role)
            if issues:
                logger.warning(
                    "Segment %s narration quality %s: %r",
                    seg.id, issues, narration)
                retry_prompt = (
                    f"{prompt}\n\nSTOP. Your last reply broke recap "
                    f"rules: {'; '.join(issues)}. Rewrite as one "
                    "complete spoken story line in present tense, "
                    "using character names, specific action/stakes, "
                    f"under {max_words} words. Narration only.")
                retry = fix_generic_character(_clean_narration(
                    provider.generate_text(
                        retry_prompt,
                        system_prompt="You are an expert anime recap "
                        "narrator. Reply with narration only.")),
                    seg, char_entries)
                if retry and not _invalid_narration(retry) and \
                        len(check_narration_quality(
                            retry, seg, char_entries, role)) < len(issues):
                    narration = retry
            bad = wrong_names(narration, char_entries, allowed_names)
            if bad:
                logger.warning(
                    "Segment %s wrong character name(s) %s: %r",
                    seg.id, bad, narration)
                # If this panel matched a bible character, the wrong
                # name becomes that character; otherwise a descriptor.
                descriptor = (matched.name if matched
                              else descriptor_from_analysis(seg))
                for name in bad:
                    narration = re.sub(
                        rf"\b{re.escape(name)}('s)?\b",
                        lambda m: descriptor + (m.group(1) or ""),
                        narration)
                narration = narration[0].upper() + narration[1:]
            narration = trim_to_complete(narration, max_words)
            if _is_repeat(narration, previous_lines):
                narration = trim_to_complete(
                    _grounded_fallback(seg, index, max_words,
                                       previous_lines), max_words)
                narration = fix_generic_character(
                    narration, seg, char_entries)
            leaked = [term for term in blocked
                      if term and term in narration.lower()]
            if leaked:
                raise RuntimeError(
                    f"Spoiler terms leaked into segment {seg.id}: {leaked}")
            seg.narration = narration
            seg.word_budget = word_budget

            # Deterministic story-so-far: an extra LLM summary call per
            # segment doubles runtime on local models and small models
            # invent dialogue that then pollutes later narration.
            spoken = [item.narration for item in project.segments
                      if item.narration]
            project.story_so_far = " ".join(spoken[-3:])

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
