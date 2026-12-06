"""Regenerate voice audio for segments whose narration changed."""
from __future__ import annotations

import asyncio
import os

from core.ai.model_registry import (
    GenerationRecord, default_registry, record_generation,
)
from core.audio.tts_factory import build_tts_engine
from core.ffmpeg_utils import probe, run_ffmpeg


def regenerate_narration(project, segment_ids, output_dir: str,
                         engine=None) -> dict:
    ids = {str(value) for value in segment_ids}
    targets = [segment for segment in project.segments
               if str(segment.id) in ids and segment.narration.strip()]
    if not targets:
        return {}
    engine = engine or build_tts_engine(project)
    voice = str(project.settings.get("voice")
                or "en-US-ChristopherNeural")
    os.makedirs(output_dir, exist_ok=True)
    results = {}
    for segment in targets:
        mp3 = os.path.join(output_dir, f"segment_{segment.id}.mp3")
        wav = os.path.join(output_dir, f"segment_{segment.id}.wav")
        asyncio.run(engine.synthesize(
            segment.narration.strip(), mp3, voice=voice))
        run_ffmpeg(["-i", mp3, "-ar", "48000", "-ac", "1", "-y", wav])
        info = probe(wav)
        segment.audio.file = wav
        segment.audio.duration = float(info["duration"])
        segment.voice_outdated = False
        provider = str(project.settings.get("tts_provider", "edge")).lower()
        model_id = {
            "edge": "edge-tts", "edge-tts": "edge-tts",
            "kokoro": "kokoro-82m", "piper": "piper",
        }.get(provider, provider)
        model = default_registry().records.get(model_id)
        record_generation(project, GenerationRecord(
            task="tts", model_id=model_id,
            model_version=model.version if model else "",
            prompt=segment.narration.strip(), output=wav,
            license=model.license if model else "",
            operation_id=str(project.settings.get("active_operation", ""))))
        results[str(segment.id)] = {
            "file": wav, "duration": float(info["duration"])}
    return results
