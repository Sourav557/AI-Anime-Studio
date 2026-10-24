"""Ollama LLM provider implementation."""
import os
from typing import List, Optional
import ollama
from core.ai.base import LLMProvider

class OllamaProvider(LLMProvider):
    def __init__(self, model: str = "qwen2.5vl:7b"):
        self.model = model

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = ollama.chat(model=self.model, messages=messages)
        return response.get("message", {}).get("content", "")

    def generate_with_images(
        self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None
    ) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        valid_images = [p for p in image_paths if os.path.exists(p)]
        messages.append({
            "role": "user",
            "content": prompt,
            "images": valid_images
        })

        response = ollama.chat(model=self.model, messages=messages)
        return response.get("message", {}).get("content", "")
