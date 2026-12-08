"""OpenAI LLM provider implementation."""
import logging
import os
import re
import time
from pathlib import Path
from typing import List, Optional
import openai
from core.ai.base import LLMProvider
from core.ai.secrets import omniroute_key_file, read_secret

logger = logging.getLogger(__name__)


def _retry_after(exc: Exception, attempt: int) -> float:
    """Return the server-requested delay for a 429, else exponential backoff."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", {}) or {}
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw:
        try:
            return min(90.0, max(2.0, float(raw)))
        except (TypeError, ValueError):
            pass
    match = re.search(r"retry(?:Delay| in)\W+([0-9.]+)s", str(exc), re.I)
    if match:
        return min(90.0, max(2.0, float(match.group(1))))
    return min(90.0, 5.0 * (2 ** attempt))

class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-4o",
        base_url: Optional[str] = None,
    ):
        resolved_base = (
            base_url
            or os.environ.get("OPENROUTER_BASE_URL")
            or os.environ.get("OMNIROUTE_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
        )
        is_openrouter = bool(
            resolved_base and "openrouter.ai" in resolved_base)
        if is_openrouter:
            key = api_key or read_secret(
                ("OPENROUTER_API_KEY",),
                Path.home() / ".openrouter" / "api_key")
            if not key:
                raise ValueError(
                    "OPENROUTER_API_KEY is required for OpenRouter "
                    "(or ~/.openrouter/api_key).")
        else:
            key = api_key or read_secret(
                ("OPENAI_API_KEY", "OMNIROUTE_API_KEY"),
                omniroute_key_file())
        if not key:
            if not resolved_base:
                raise ValueError(
                    "OPENAI_API_KEY / OMNIROUTE_API_KEY is required, "
                    "or configure an OpenAI-compatible base URL.")
            key = "local"
        self.api_key = key
        kwargs = {"api_key": self.api_key}
        if resolved_base:
            kwargs["base_url"] = resolved_base
        if is_openrouter:
            kwargs["default_headers"] = {
                "HTTP-Referer": "https://animeaistudio.local",
                "X-Title": "Anime AI Studio",
            }
        self.client = openai.OpenAI(**kwargs)
        self.model = model
        self.base_url = resolved_base or ""

    def _create(self, **kwargs):
        """Retry rate limits using the server's retry window."""
        for attempt in range(5):
            try:
                return self.client.chat.completions.create(**kwargs)
            except openai.RateLimitError as exc:
                if attempt == 4:
                    raise
                delay = _retry_after(exc, attempt)
                logger.warning(
                    "Provider rate limit hit; retrying in %.1fs (%d/4)",
                    delay, attempt + 1)
                time.sleep(delay)
            except openai.APIStatusError as exc:
                if getattr(exc, "status_code", None) != 429 or attempt == 4:
                    raise
                delay = _retry_after(exc, attempt)
                logger.warning(
                    "Provider 429; retrying in %.1fs (%d/4)",
                    delay, attempt + 1)
                time.sleep(delay)

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = self._create(
            model=self.model,
            messages=messages,
            max_tokens=4000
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

        response = self._create(
            model=self.model,
            messages=messages,
            max_tokens=4000
        )
        return response.choices[0].message.content or ""

