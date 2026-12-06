"""Narration translation through the provider-agnostic LLM interface."""
from __future__ import annotations

from core.ai.base import LLMProvider
from core.semantic.protocol import CostEstimate, OperationEnvelope


SYSTEM = (
    "You translate video narration. Return only the translated text, no quotes, "
    "no notes, no markdown.")


def translate_text(provider: LLMProvider, text: str,
                   language: str) -> str:
    if not text.strip():
        return text
    prompt = f"Target language: {language}\nNarration:\n{text}"
    result = provider.generate_text(prompt, system_prompt=SYSTEM).strip()
    if not result:
        raise ValueError("translation provider returned empty text")
    return result


def translation_operation(project, provider: LLMProvider, language: str,
                          segment_ids=None) -> OperationEnvelope:
    wanted = ({str(value) for value in segment_ids}
              if segment_ids is not None else None)
    before = {}
    after = {}
    for segment in project.segments:
        key = str(segment.id)
        if wanted is not None and key not in wanted:
            continue
        source = segment.narration.strip()
        if not source:
            continue
        before[key] = source
        after[key] = translate_text(provider, source, language)
    if not after:
        raise ValueError("no narration to translate")
    return OperationEnvelope(
        kind="translate_narration", target=language,
        before=before, after=after, affected=list(after),
        confidence=0.85,
        cost=CostEstimate(note="provider token cost not configured"),
        created_by="agent")
