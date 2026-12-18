"""Tests for commercial voice profiles and audio mastering."""
import math
import os
import struct
import wave

import pytest

from core.audio.mastering import master_audio
from core.audio.tts_azure import AzureTTSEngine
from core.audio.tts_factory import build_tts_engine
from core.audio.voice_profile import apply_pronunciation, get_voice_profile
from core.project import Project


def _tone(path):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(48000)
        for index in range(48000):
            value = int(12000 * math.sin(2 * math.pi * 220 * index / 48000))
            handle.writeframes(struct.pack("<h", value))


def test_voice_profile_legacy_and_pronunciation():
    project = Project(settings={
        "voice": "en-US-AvaNeural", "voice_rate": "-8%",
        "pronunciation": {"Pabella": "pa-BELL-ah"},
    })
    profile = get_voice_profile(project)
    assert profile["voice"] == "en-US-AvaNeural"
    assert profile["rate"] == "-8%"
    assert apply_pronunciation("Pabella is here.", profile["pronunciation"]) == \
        "pa-BELL-ah is here."


def test_mastering_produces_valid_audio(tmp_path):
    source = tmp_path / "raw.wav"
    output = tmp_path / "master.wav"
    _tone(source)
    master_audio(str(source), str(output))
    assert output.exists()
    assert output.stat().st_size > 1000


def test_azure_ssml_contains_style_and_prosody():
    engine = AzureTTSEngine("test-key", "eastus")
    ssml = engine.build_ssml(
        "Hello", "en-US-AndrewMultilingualNeural", "-4%", "-2Hz", "documentary")
    assert "mstts:express-as" in ssml
    assert 'rate="-4%"' in ssml
    assert "Hello" in ssml


def test_factory_defaults_to_local_first():
    # Free/local default: Piper/Kokoro when a local model is present,
    # Edge only as the no-local-model fallback. Explicit choice wins.
    engine = build_tts_engine(Project())
    assert engine.__class__.__name__ in (
        "PiperTTSEngine", "KokoroTTSEngine", "EdgeTTSEngine")
    explicit = build_tts_engine(
        Project(settings={"tts_provider": "edge"}))
    assert explicit.__class__.__name__ == "EdgeTTSEngine"
