"""Kokoro-82M local TTS adapter using the torch-free ONNX runtime."""
from __future__ import annotations

import asyncio
import os
import sys
import wave
from pathlib import Path

import numpy as np

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe
from core.audio.voice_catalog import KOKORO_VOICES

_LANG = {
    "a": "en-us", "b": "en-gb", "j": "ja", "z": "cmn",
    "e": "es", "f": "fr-fr", "h": "hi", "i": "it", "p": "pt-br",
}


def _model_base() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        for candidate in (base / "models", base / "_internal" / "models"):
            if candidate.exists():
                return candidate
    return Path("models")


def model_paths():
    base = _model_base()
    model = os.environ.get("KOKORO_MODEL", str(base / "kokoro" / "kokoro-v1.0.onnx"))
    voices = os.environ.get(
        "KOKORO_VOICES", str(base / "kokoro" / "voices-v1.0.bin"))
    return model, voices


def kokoro_available() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    model, voices = model_paths()
    return os.path.exists(model) and os.path.exists(voices)


class KokoroTTSEngine(TTSEngine):
    def __init__(self):
        if not kokoro_available():
            raise RuntimeError(
                "Kokoro ONNX is not ready. Install kokoro-onnx and place "
                "kokoro-v1.0.onnx + voices-v1.0.bin in models/kokoro/.")
        from kokoro_onnx import Kokoro
        model, voices = model_paths()
        self._kokoro = Kokoro(model, voices)

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "af_heart", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        return await asyncio.to_thread(
            self._synthesize_sync, text, output_path, voice)

    def _synthesize_sync(self, text: str, output_path: str, voice: str) -> float:
        lang = _LANG.get(voice[:1], "en-us")
        samples, sample_rate = self._kokoro.create(
            text, voice=voice, speed=1.0, lang=lang)
        if samples is None or len(samples) == 0:
            raise RuntimeError("Kokoro returned no audio")
        wav_path = output_path if output_path.lower().endswith(".wav") else output_path + ".tmp.wav"
        os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
        pcm = np.clip(samples, -1.0, 1.0)
        pcm = (pcm * 32767).astype(np.int16)
        with wave.open(wav_path, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(int(sample_rate))
            handle.writeframes(pcm.tobytes())
        if wav_path != output_path:
            from core.ffmpeg_utils import run_ffmpeg
            run_ffmpeg(["-i", wav_path, "-y", output_path])
            os.remove(wav_path)
        return float(probe(output_path).get("duration", 0.0))
