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
        resp = provider.generate_text(
            prompt + ' Respond with JSON only: '
            '{"title": "...", "description": "...", "hashtags": ["#..."]}',
            system_prompt="You are a YouTube Shorts SEO expert.")
        import json as _json
        import re as _re
        match = _re.search(r"\{.*\}", resp, _re.DOTALL)
        data = _json.loads(match.group(0)) if match else {}
        title = str(data.get("title") or "").strip()
        description = str(data.get("description") or "").strip()
        tags = data.get("hashtags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        tags = [t if t.startswith("#") else f"#{t}" for t in map(str, tags)]
        if not title or not description:
            raise ValueError("SEO provider returned incomplete metadata")
        return {"title": title, "description": description,
                "hashtags": tags or ["#anime", "#recap", "#shorts"]}
    except Exception as exc:
        logger.warning("SEO generation fell back to generic metadata: %s", exc)
        return {
            "title": f"Anime Recap Highlight #{short_index}",
            "description": "Don't miss this insane moment! "
                           "(generic fallback — AI SEO unavailable)",
            "hashtags": ["#anime", "#shorts"],
            "fallback": True,
        }
