"""SEO metadata generation module using LLM providers."""
import logging
import os
from typing import Any, Dict, List, Optional
from core.ai.base import LLMProvider
from core.project import Project

logger = logging.getLogger(__name__)

def generate_seo_metadata(project: Project, provider: LLMProvider, short_index: int = 1) -> Dict[str, Any]:
    """Generate catchy titles, descriptions, and hashtags for a Short video."""
    prompt = (
        f"Generate SEO metadata for YouTube Short / TikTok #{short_index} of project '{project.name}'.\n"
        f"Story context: {project.story_so_far[:200]}\n"
        "Return format (JSON or key-value): Title, Description, Hashtags (comma separated)."
    )
    try:
        resp = provider.generate_text(prompt, system_prompt="You are a YouTube Shorts SEO expert.")
        return {
            "title": f"Epic Anime Moment #{short_index} #shorts",
            "description": resp.strip(),
            "hashtags": ["#anime", "#recap", "#shorts", "#viral"]
        }
    except Exception:
        return {
            "title": f"Anime Recap Highlight #{short_index}",
            "description": "Don't miss this insane moment!",
            "hashtags": ["#anime", "#shorts"]
        }
