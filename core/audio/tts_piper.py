"""Piper local TTS adapter (optional dependency)."""
from __future__ import annotations

import asyncio
import os
import wave

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class PiperTTSEngine(TTSEngine):
    def __init__(self, model_path: str):
        if not model_path or not os.path.exists(model_path):
            raise RuntimeError(
                "Piper voice model not found. Set piper_model_path or put an "
                ".onnx voice in models/piper/.")
        try:
            from piper import PiperVoice
        except ImportError as exc:
            raise RuntimeError(
                "Piper is not installed. Run: pip install piper-tts"
            ) from exc
        self.model_path = model_path
        self._voice = PiperVoice.load(model_path)

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        return await asyncio.to_thread(self._synthesize_sync, text, output_path)

    def _synthesize_sync(self, text: str, output_path: str) -> float:
        if not output_path.lower().endswith(".wav"):
            raise ValueError("Piper writes WAV; use a .wav output path")
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with wave.open(output_path, "wb") as wav_file:
            self._voice.synthesize_wav(text, wav_file)
        return float(probe(output_path).get("duration", 0.0))


def discover_piper_models(directory: str = "models/piper"):
    if not os.path.isdir(directory):
        return []
    return [
        os.path.join(directory, name)
        for name in sorted(os.listdir(directory))
        if name.lower().endswith(".onnx")
    ]


def piper_available() -> bool:
    try:
        import piper  # noqa: F401
        return True
    except ImportError:
        return False
