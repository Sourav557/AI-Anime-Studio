"""MeloTTS local adapter (optional dependency)."""
from __future__ import annotations

import asyncio
import os

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class MeloTTSVoice:
    """Small lazily-loaded MeloTTS wrapper for one language."""

    def __init__(self, language: str = "EN"):
        try:
            from melo.api import TTS
        except ImportError as exc:
            raise RuntimeError(
                "MeloTTS is not installed. Run: pip install melotts"
            ) from exc
        self.language = language
        self.model = TTS(language=language, device="auto")

    def speak(self, text: str, output_path: str, speaker: str):
        speaker_id = self.model.hps.data.spk2id.get(speaker)
        if speaker_id is None:
            raise ValueError(f"Unknown MeloTTS speaker: {speaker}")
        self.model.tts_to_file(
            text, speaker_id, output_path, speed=1.0)


class MeloTTSEngine(TTSEngine):
    def __init__(self, language: str = "EN"):
        self.language = language
        self._model = None

    def _ensure(self):
        if self._model is None:
            self._model = MeloTTSVoice(self.language)

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "EN-US", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        return await asyncio.to_thread(
            self._synthesize_sync, text, output_path, voice)

    def _synthesize_sync(self, text: str, output_path: str, voice: str) -> float:
        self._ensure()
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        self._model.speak(text, output_path, voice)
        return float(probe(output_path).get("duration", 0.0))


def melo_available() -> bool:
    try:
        import melo  # noqa: F401
        return True
    except ImportError:
        return False
