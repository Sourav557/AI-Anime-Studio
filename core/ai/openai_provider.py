"""OpenAI LLM provider implementation."""
import os
from typing import List, Optional
import openai
from core.ai.base import LLMProvider
from core.ai.secrets import omniroute_key_file, read_secret

class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o",
        base_url: Optional[str] = None,
    ):
        self.api_key = api_key or read_secret(
            ("OPENAI_API_KEY", "OMNIROUTE_API_KEY"),
            omniroute_key_file(),
        )
        resolved_base = (
            base_url
            or os.environ.get("OMNIROUTE_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
        )
        if not self.api_key:
            if not resolved_base:
                raise ValueError(
                    "OPENAI_API_KEY / OMNIROUTE_API_KEY is required, "
                    "or configure an OpenAI-compatible base URL.")
            self.api_key = "local"
        kwargs = {"api_key": self.api_key}
        if resolved_base:
            kwargs["base_url"] = resolved_base
        self.client = openai.OpenAI(**kwargs)
        self.model = model

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=1500
        )
        return response.choices[0].message.content or ""

    def generate_with_images(
        self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None
    ) -> str:
        import base64
        messages_content: List[dict] = []
        messages_content.append({"type": "text", "text": prompt})

        for path in image_paths:
            if not os.path.exists(path):
                continue
            with open(path, "rb") as f:
                img_data = f.read()
            b64_data = base64.b64encode(img_data).decode("utf-8")
            ext = path.lower().split(".")[-1]
            mime = "image/jpeg"
            if ext == "png":
                mime = "image/png"
            elif ext == "webp":
                mime = "image/webp"

            messages_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64_data}"}
            })

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": messages_content})

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=1500
        )
        return response.choices[0].message.content or ""
