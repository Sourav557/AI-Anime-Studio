"""Build a licensed TTS engine from project settings or environment."""
from __future__ import annotations

import os

from core.audio.tts_azure import AzureTTSEngine
from core.audio.tts_edge import EdgeTTSEngine
from core.audio.tts_elevenlabs import ElevenLabsTTSEngine
from core.audio.tts_openai import OpenAITTSEngine
from core.audio.tts_kokoro import KokoroTTSEngine
from core.audio.tts_melotts import MeloTTSEngine
from core.audio.tts_piper import PiperTTSEngine, discover_piper_models
from core.audio.tts_qwen import QwenTTSEngine
from core.project import Project


def build_tts_engine(project: Project):
    profile = project.settings.get("voice_profile") or {}
    provider = str(project.settings.get("tts_provider")
                   or profile.get("provider") or "edge").lower()
    if provider in ("edge", "edge-tts", "edgetts"):
        return EdgeTTSEngine()
    if provider == "azure":
        key = (project.settings.get("azure_speech_key")
               or os.environ.get("AZURE_SPEECH_KEY"))
        region = (project.settings.get("azure_speech_region")
                  or os.environ.get("AZURE_SPEECH_REGION"))
        if not key or not region:
            raise ValueError(
                "Azure TTS requires AZURE_SPEECH_KEY and AZURE_SPEECH_REGION.")
        return AzureTTSEngine(key, region)
    if provider in ("kokoro", "kokoro-82m"):
        return KokoroTTSEngine()
    if provider == "piper":
        path = (project.settings.get("piper_model_path")
                or os.environ.get("PIPER_MODEL"))
        if not path:
            models = discover_piper_models()
            path = models[0] if models else ""
        return PiperTTSEngine(path)
    if provider in ("melotts", "melo"):
        return MeloTTSEngine()
    if provider in ("qwen3", "qwen", "qwen-tts"):
        return QwenTTSEngine(project.settings.get("qwen_tts_url"))
    if provider in ("openai", "open-ai"):
        key = (project.settings.get("openai_key")
               or os.environ.get("OPENAI_API_KEY"))
        if not key:
            raise ValueError("OpenAI TTS requires OPENAI_API_KEY.")
        return OpenAITTSEngine(key)
    if provider in ("elevenlabs", "eleven-labs", "11labs"):
        key = (project.settings.get("elevenlabs_key")
               or os.environ.get("ELEVENLABS_API_KEY"))
        if not key:
            raise ValueError("ElevenLabs TTS requires ELEVENLABS_API_KEY.")
        return ElevenLabsTTSEngine(key)
    raise ValueError(f"Unknown TTS provider: {provider}")
