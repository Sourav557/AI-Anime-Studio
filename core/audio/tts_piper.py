"""Piper local TTS adapter (optional dependency)."""
from __future__ import annotations

import asyncio
import os
import subprocess
import wave

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


def _piper_binary():
    candidates = [
        os.environ.get("PIPER_BIN", ""),
        os.path.join("tools", "piper", "piper", "piper.exe"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return os.path.abspath(path)
    return ""


class PiperTTSEngine(TTSEngine):
    def __init__(self, model_path: str):
        if not model_path or not os.path.exists(model_path):
            raise RuntimeError(
                "Piper voice model not found. Set piper_model_path or put an "
                ".onnx voice in models/piper/.")
        self.model_path = model_path
        self._voice = None
        self.binary = _piper_binary()
        if not self.binary:
            try:
                from piper import PiperVoice
            except ImportError as exc:
                raise RuntimeError(
                    "Piper is not installed. Install piper-tts or the "
                    "standalone piper.exe under tools/piper/."
                ) from exc
            self._voice = PiperVoice.load(model_path)

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "", rate: str = "-4%",
                         pitch: str = "+0Hz", style: str = "documentary") -> float:
        return await asyncio.to_thread(self._synthesize_sync, text, output_path)

    def _synthesize_sync(self, text: str, output_path: str) -> float:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        wav_path = (output_path if output_path.lower().endswith(".wav")
                    else output_path + ".tmp.wav")
        if self._voice is not None:
            with wave.open(wav_path, "wb") as wav_file:
                self._voice.synthesize_wav(text, wav_file)
        else:
            result = subprocess.run(
                [self.binary, "-m", self.model_path, "-f", wav_path],
                input=text, text=True, capture_output=True, timeout=180)
            if result.returncode != 0 or not os.path.exists(wav_path):
                raise RuntimeError(
                    f"Piper failed: {result.stderr.strip()[:400]}")
        if wav_path != output_path:
            from core.ffmpeg_utils import run_ffmpeg
            run_ffmpeg(["-i", wav_path, "-y", output_path])
            os.remove(wav_path)
        return float(probe(output_path).get("duration", 0.0))


def discover_piper_models(directory: str = "models/piper"):
    candidates = [directory]
    try:
        from core.preferences import models_directory
        root = models_directory()
    except Exception:
        root = ""
    if root:
        candidates = [os.path.join(root, "piper"), root] + candidates
    found = []
    for candidate in candidates:
        if not os.path.isdir(candidate):
            continue
        for name in sorted(os.listdir(candidate)):
            path = os.path.join(candidate, name)
            if name.lower().endswith(".onnx") and path not in found:
                found.append(path)
    return found


def piper_available() -> bool:
    if _piper_binary():
        return True
    try:
        import piper  # noqa: F401
        return True
    except ImportError:
        return False
