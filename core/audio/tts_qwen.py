"""Qwen3-TTS local gateway adapter (OpenAI-compatible local server)."""
from __future__ import annotations

import os

import requests

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class QwenTTSEngine(TTSEngine):
    """Calls a local Qwen3-TTS FastAPI/OpenAI-compatible server.

    Run the Qwen3-TTS 0.6B model as a local endpoint, for example:
      QWEN_TTS_URL=http://127.0.0.1:8002
    This keeps the 4 GB GPU out of the main Qt process.
    """

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or os.environ.get("QWEN_TTS_URL")
                         or "http://127.0.0.1:8002").rstrip("/")
        self.api_key = api_key or os.environ.get("QWEN_TTS_API_KEY", "")

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "Aiden", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = requests.post(
            f"{self.base_url}/v1/audio/speech",
            headers=headers,
            json={
                "model": "qwen3-tts-0.6b",
                "input": text,
                "voice": voice,
                "response_format": "wav",
            },
            timeout=300,
        )
        if response.status_code >= 400:
            raise RuntimeError(
                f"Qwen3-TTS failed ({response.status_code}): "
                f"{response.text[:300]}")
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as handle:
            handle.write(response.content)
        return float(probe(output_path).get("duration", 0.0))


def qwen_available(base_url: str | None = None) -> bool:
    url = (base_url or os.environ.get("QWEN_TTS_URL")
           or "http://127.0.0.1:8002").rstrip("/")
    try:
        return requests.get(f"{url}/health", timeout=2).status_code < 500
    except requests.RequestException:
        return False
