"""ElevenLabs commercial TTS adapter."""
from __future__ import annotations

import requests

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class ElevenLabsTTSEngine(TTSEngine):
    def __init__(self, api_key: str, model_id: str = "eleven_multilingual_v2"):
        if not api_key:
            raise ValueError("ElevenLabs TTS requires an API key")
        self.api_key = api_key
        self.model_id = model_id

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "21m00Tcm4TlvDq8ikWAM",
                         rate: str = "-4%", pitch: str = "+0Hz",
                         style: str = "documentary") -> float:
        # ElevenLabs expects a voice ID in the URL; `voice` is the ID here.
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}"
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {
                "stability": 0.45,
                "similarity_boost": 0.75,
                "style": 0.35,
                "use_speaker_boost": True,
            },
        }
        response = requests.post(
            url,
            headers={"xi-api-key": self.api_key, "Content-Type": "application/json"},
            json=payload, timeout=120)
        if response.status_code >= 400:
            raise RuntimeError(
                f"ElevenLabs TTS failed ({response.status_code}): {response.text[:300]}")
        with open(output_path, "wb") as handle:
            handle.write(response.content)
        info = probe(output_path)
        return float(info.get("duration", 0.0))
