"""Google Gemini provider through the OpenAI-compatible endpoint."""
from __future__ import annotations

from typing import Optional

from core.ai.openai_provider import OpenAIProvider
from core.ai.secrets import read_secret


class GeminiProvider(OpenAIProvider):
    def __init__(self, api_key: Optional[str] = None,
                 model: str = "gemini-3.8-flash",
                 base_url: Optional[str] = None):
        key = api_key or read_secret(("GEMINI_API_KEY", "GOOGLE_API_KEY"))
        if not key:
            raise ValueError(
                "GEMINI_API_KEY or GOOGLE_API_KEY is required.")
        super().__init__(
            api_key=key,
            model=model,
            base_url=base_url or (
                "https://generativelanguage.googleapis.com/v1beta/openai/"),
        )
