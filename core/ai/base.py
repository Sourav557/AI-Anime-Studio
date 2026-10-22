"""Provider-agnostic LLM interface."""
import abc
from typing import Any, Dict, List, Optional

class LLMProvider(abc.ABC):
    @abc.abstractmethod
    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        """Generate text from prompt and optional system prompt."""
        pass

    @abc.abstractmethod
    def generate_with_images(
        self, prompt: str, image_paths: List[str], system_prompt: Optional[str] = None
    ) -> str:
        """Generate text analyzing images and prompt."""
        pass
