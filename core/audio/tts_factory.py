"""Build a licensed TTS engine from project settings or environment."""
from __future__ import annotations

import os

from core.project import Project


def default_tts_provider(project: Project) -> str:
    """Local-first default: Kokoro, then Piper, then Edge (network).

    Only used when the user has not chosen a provider explicitly; an
    explicit choice is respected and errors clearly if unavailable.
    """
    from core.audio.tts_kokoro import kokoro_available
    from core.audio.tts_piper import discover_piper_models
    if kokoro_available():
        return "kokoro"
    if discover_piper_models():
        return "piper"
    import logging
    logging.getLogger(__name__).warning(
        "No local TTS model found (Kokoro/Piper); falling back to "
        "Edge-TTS, which needs an internet connection.")
    return "edge"


def build_tts_engine(project: Project):
    profile = project.settings.get("voice_profile") or {}
    explicit = project.settings.get("tts_provider") or profile.get("provider")
    # The legacy default profile hard-codes provider=edge; treat that as
    # "not chosen" unless the user also picked a non-default voice, so the
    # local-first chain applies to existing projects too.
    if explicit == "edge" and not project.settings.get("tts_provider"):
        explicit = None
    provider = str(explicit or default_tts_provider(project)).lower()
    if provider in ("edge", "edge-tts", "edgetts"):
        from core.audio.tts_edge import EdgeTTSEngine
        return EdgeTTSEngine()
    if provider == "azure":
        key = (project.settings.get("azure_speech_key")
               or os.environ.get("AZURE_SPEECH_KEY"))
        region = (project.settings.get("azure_speech_region")
                  or os.environ.get("AZURE_SPEECH_REGION"))
        if not key or not region:
            raise ValueError(
                "Azure TTS requires AZURE_SPEECH_KEY and AZURE_SPEECH_REGION.")
        from core.audio.tts_azure import AzureTTSEngine
        return AzureTTSEngine(key, region)
    if provider in ("kokoro", "kokoro-82m"):
        from core.audio.tts_kokoro import KokoroTTSEngine
        return KokoroTTSEngine()
    if provider == "piper":
        path = (project.settings.get("piper_model_path")
                or os.environ.get("PIPER_MODEL"))
        if not path:
            from core.audio.tts_piper import discover_piper_models
            models = discover_piper_models()
            path = models[0] if models else ""
        from core.audio.tts_piper import PiperTTSEngine
        return PiperTTSEngine(path)
    if provider in ("melotts", "melo"):
        from core.audio.tts_melotts import MeloTTSEngine
        return MeloTTSEngine()
    if provider in ("qwen3", "qwen", "qwen-tts"):
        from core.audio.tts_qwen import QwenTTSEngine
        return QwenTTSEngine(project.settings.get("qwen_tts_url"))
    if provider in ("openai", "open-ai"):
        key = (project.settings.get("openai_key")
               or os.environ.get("OPENAI_API_KEY"))
        if not key:
            raise ValueError("OpenAI TTS requires OPENAI_API_KEY.")
        from core.audio.tts_openai import OpenAITTSEngine
        return OpenAITTSEngine(key)
    if provider in ("elevenlabs", "eleven-labs", "11labs"):
        key = (project.settings.get("elevenlabs_key")
               or os.environ.get("ELEVENLABS_API_KEY"))
        if not key:
            raise ValueError("ElevenLabs TTS requires ELEVENLABS_API_KEY.")
        from core.audio.tts_elevenlabs import ElevenLabsTTSEngine
        return ElevenLabsTTSEngine(key)
    raise ValueError(f"Unknown TTS provider: {provider}")
