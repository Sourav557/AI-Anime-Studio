"""OpenAI text-to-speech adapter."""
from __future__ import annotations

import requests

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class OpenAITTSEngine(TTSEngine):
    def __init__(self, api_key: str, model: str = "gpt-4o-mini-tts"):
        if not api_key:
            raise ValueError("OpenAI TTS requires an API key")
        self.api_key = api_key
        self.model = model

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "alloy", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        response = requests.post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "voice": voice,
                "input": text,
                "response_format": "wav",
                "instructions": (
                    "Natural, fluent documentary narrator. Warm, grounded, "
                    "clear pauses, not robotic."),
            },
            timeout=120,
        )
        if response.status_code >= 400:
            raise RuntimeError(
                f"OpenAI TTS failed ({response.status_code}): {response.text[:300]}")
        with open(output_path, "wb") as handle:
            handle.write(response.content)
        return float(probe(output_path).get("duration", 0.0))
