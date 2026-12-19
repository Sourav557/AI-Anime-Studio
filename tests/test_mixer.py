"""Tests for core/audio/mixer.py timing fit logic."""
import asyncio
import math
import struct
import wave

from core.project import Project, Segment, Visual
from core.audio.mixer import process_segment_audio_and_timing


class _FakeTTS:
    async def synthesize(self, text, output_path, voice="", rate="-4%",
                         pitch="+0Hz", style="documentary"):
        duration = 0.5
        sample_rate = 16000
        frames = b"".join(
            struct.pack("<h", int(4000 * math.sin(2 * math.pi * 440 * i / sample_rate)))
            for i in range(int(sample_rate * duration))
        )
        with wave.open(output_path, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(sample_rate)
            handle.writeframes(frames)
        return duration


def test_timing_fit_logic(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "core.audio.tts_factory.build_tts_engine",
        lambda project: _FakeTTS())
    proj = Project(name="test_audio_fit")
    proj.settings["tts_provider"] = "fake"
    proj.settings["voice_profile"] = {
        "provider": "fake", "voice": "test", "master": False}
    seg = Segment(id=1, visual=Visual(start=0.0, end=1.0),
                  narration="Short test audio sentence.")
    proj.add_segment(seg)

    audio_dir = str(tmp_path / "audio")
    results = asyncio.run(process_segment_audio_and_timing(
        proj, llm_provider=None, output_audio_dir=audio_dir))
    assert len(results) == 1
    assert results[0]["id"] == 1
    assert proj.segments[0].audio.file is not None
    assert proj.segments[0].audio.duration == 0.5
