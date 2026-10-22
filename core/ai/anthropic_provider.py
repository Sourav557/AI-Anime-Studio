"""Anthropic LLM provider implementation."""
import os
from typing import List, Optional
import anthropic
from core.ai.base import LLMProvider

class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: Optional[str] = None, model: str = "claude-3-5-sonnet-20241022"):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable or api_key parameter is required.")
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.model = model

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        kwargs: dict = {
            "model": self.model,
            "max_tokens": 1500,
            "messages": [{"role": "user", "content": prompt}]
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        response = self.client.messages.create(**kwargs)
        return response.content[0].text

    def generate_with_images(
        self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None
    ) -> str:
        import base64
        content: List[dict] = []

        for path in image_paths:
            if not os.path.exists(path):
                continue
            with open(path, "rb") as f:
                img_data = f.read()
            b64_data = base64.b64encode(img_data).decode("utf-8")
            ext = path.lower().split(".")[-1]
            media_type = "image/jpeg"
            if ext == "png":
                media_type = "image/png"
            elif ext in ["webp"]:
                media_type = "image/webp"

            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": b64_data
                }
            })

        content.append({"type": "text", "text": prompt})

        kwargs: dict = {
            "model": self.model,
            "max_tokens": 1500,
            "messages": [{"role": "user", "content": content}]
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        response = self.client.messages.create(**kwargs)
        return response.content[0].text
