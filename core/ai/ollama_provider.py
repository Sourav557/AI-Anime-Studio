"""Ollama LLM provider implementation."""
import os
from typing import List, Optional
from core.ai.base import LLMProvider

class OllamaProvider(LLMProvider):
    def __init__(self, model: str = "qwen2.5vl:7b"):
        self.model = model

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return self._chat(messages)

    def _chat(self, messages) -> str:
        try:
            import ollama
        except ImportError as exc:
            raise RuntimeError(
                "Ollama provider requires the ollama package: "
                "pip install ollama") from exc
        # Bound generation: without num_predict a local model can ramble
        # to the full context window, which on CPU takes many minutes
        # per panel. 384 tokens is ample for analysis/narration calls.
        try:
            num_predict = int(os.environ.get("OLLAMA_NUM_PREDICT", "384"))
        except ValueError:
            num_predict = 384
        try:
            response = ollama.chat(
                model=self.model, messages=messages,
                options={"num_predict": num_predict, "temperature": 0.7})
        except Exception as exc:
            raise RuntimeError(
                f"Could not reach Ollama model '{self.model}'. Is Ollama "
                f"running and the model pulled? Try: ollama pull "
                f"{self.model}  (original error: {exc})") from exc
        content = response.get("message", {}).get("content", "")
        if not content.strip():
            raise RuntimeError(
                f"Ollama model '{self.model}' returned an empty response.")
        return content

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

        return self._chat(messages)
