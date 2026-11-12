"""Kokoro-82M local TTS adapter (optional dependency)."""
from __future__ import annotations

import asyncio
import os

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe, run_ffmpeg
from core.audio.voice_catalog import KOKORO_VOICES

_LANG = {
    "a": "en-US", "b": "en-GB", "j": "ja-JP", "z": "zh-CN",
    "e": "es-ES", "f": "fr-FR", "h": "hi-IN", "i": "it-IT", "p": "pt-BR",
}


class KokoroTTSEngine(TTSEngine):
    def __init__(self):
        try:
            import kokoro  # noqa: F401
            import soundfile  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "Kokoro is not installed. Run: pip install kokoro soundfile"
            ) from exc
        self._pipelines = {}

    def _pipeline(self, voice: str):
        from kokoro import KPipeline
        lang_code = voice[0] if voice[:1] in _LANG else "a"
        if lang_code not in self._pipelines:
            self._pipelines[lang_code] = KPipeline(lang_code=lang_code)
        return self._pipelines[lang_code]

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "af_heart", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        return await asyncio.to_thread(
            self._synthesize_sync, text, output_path, voice)

    def _synthesize_sync(self, text: str, output_path: str, voice: str) -> float:
        import numpy as np
        import soundfile as sf
        pipeline = self._pipeline(voice)
        chunks = []
        for _gs, _ps, audio in pipeline(text, voice=voice, speed=1.0):
            chunks.append(audio)
        if not chunks:
            raise RuntimeError("Kokoro returned no audio")
        audio = np.concatenate(chunks)
        wav_path = output_path if output_path.lower().endswith(".wav") else output_path + ".tmp.wav"
        os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
        sf.write(wav_path, audio, 24000)
        if wav_path != output_path:
            run_ffmpeg(["-i", wav_path, "-y", output_path])
            os.remove(wav_path)
        return float(probe(output_path).get("duration", 0.0))


def kokoro_available() -> bool:
    try:
        import kokoro  # noqa: F401
        import soundfile  # noqa: F401
        return True
    except ImportError:
        return False


def kokoro_voices():
    return list(KOKORO_VOICES)
