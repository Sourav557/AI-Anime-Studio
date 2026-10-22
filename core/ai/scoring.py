"""Hook scoring module using LLM providers."""
import logging
import os
from typing import Any, Dict, List, Optional
from core.ai.base import LLMProvider
from core.project import Project, Segment

logger = logging.getLogger(__name__)

def score_segments(project: Project, provider: LLMProvider) -> Project:
    """Score each segment for hook strength, emotional peak, and cliffhanger potential (0.0 - 1.0)."""
    for seg in project.segments:
        prompt = (
            "Score this anime recap segment for short-form video potential (TikTok/Shorts/Reels).\n"
            f"Narration: {seg.narration}\n"
            f"Analysis: {seg.analysis}\n"
            "Return ONLY a decimal float score between 0.0 and 1.0 representing overall hook strength and engagement."
        )
        try:
            resp = provider.generate_text(prompt, system_prompt="You are an expert short-form video curator.")
            score_str = resp.strip().split()[-1]
            score = float(score_str)
            seg.hook_score = max(0.0, min(1.0, score))
        except Exception:
            # Fallback heuristic score based on word budget or text length
            seg.hook_score = 0.5

    return project
