"""DeepSeek provider via its OpenAI-compatible API."""
from __future__ import annotations

from typing import Optional

from core.ai.openai_provider import OpenAIProvider
from core.ai.secrets import read_secret


class DeepSeekProvider(OpenAIProvider):
    def __init__(self, api_key: Optional[str] = None,
                 model: str = "deepseek-chat",
                 base_url: Optional[str] = None):
        key = api_key or read_secret(("DEEPSEEK_API_KEY",))
        if not key:
            raise ValueError(
                "DEEPSEEK_API_KEY is required for the DeepSeek provider.")
        super().__init__(
            api_key=key,
            model=model,
            base_url=base_url or "https://api.deepseek.com/v1",
        )
