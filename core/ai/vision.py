"""Vision analysis module for comic/manga panels using multimodal LLM providers."""
import logging
import os
from typing import Any, Dict, List, Optional, Tuple
from core.ai.base import LLMProvider
from core.project import Project, Segment

logger = logging.getLogger(__name__)

def analyze_comic_panel(
    segment: Segment,
    project: Project,
    provider: LLMProvider
) -> Tuple[str, List[str]]:
    """Analyze comic panel image with vision LLM to return scene analysis and characters."""
    panel_path = segment.visual.file
    if not panel_path or not os.path.exists(panel_path):
        return segment.analysis, segment.characters

    prompt = (
        "Analyze this comic/webtoon panel in detail for an anime recap video.\n"
        f"Cast list: {project.cast}\n"
        f"Story so far: {project.story_so_far}\n"
        "Provide a clear description of what is happening in this panel."
    )

    try:
        response = provider.generate_with_images(
            prompt=prompt,
            image_paths=[panel_path],
            system_prompt="You are an expert manga/webtoon vision analyst."
        )
        analysis = response.strip()
        return analysis, segment.characters
    except Exception as e:
        logger.warning(f"Vision analysis failed for panel {segment.id}: {e}")
        return segment.analysis, segment.characters
