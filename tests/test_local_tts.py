"""Tests for optional local TTS adapters without downloading models."""
import asyncio
import io
import wave

import pytest

from core.audio.tts_piper import PiperTTSEngine, discover_piper_models
from core.audio.tts_qwen import QwenTTSEngine


def _wav_bytes(seconds=1.0, rate=24000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def test_piper_requires_existing_model(tmp_path):
    missing = tmp_path / "missing.onnx"
    with pytest.raises(RuntimeError, match="not found"):
        PiperTTSEngine(str(missing))


def test_discover_piper_models(tmp_path):
    (tmp_path / "voice.onnx").write_bytes(b"model")
    assert discover_piper_models(str(tmp_path)) == [str(tmp_path / "voice.onnx")]


def test_qwen_gateway_synthesis(monkeypatch, tmp_path):
    class Response:
        status_code = 200
        content = _wav_bytes()

    monkeypatch.setattr(
        "core.audio.tts_qwen.requests.post",
        lambda *args, **kwargs: Response())
    output = tmp_path / "qwen.wav"
    duration = asyncio.run(QwenTTSEngine("http://127.0.0.1:8002").synthesize(
        "Hello", str(output), voice="Aiden"))
    assert output.exists()
    assert duration > 0.5
