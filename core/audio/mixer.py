"""TTS and timing-fit rendering module matching CLAUDE.md quality rules."""
import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

from core.ai.base import LLMProvider
from core.audio.tts_edge import EdgeTTSEngine
from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import Project, Segment

logger = logging.getLogger(__name__)

async def process_segment_audio_and_timing(
    project: Project,
    llm_provider: Optional[LLMProvider] = None,
    output_audio_dir: str = "samples/audio"
) -> List[Dict[str, Any]]:
    """Synthesize TTS audio per segment, apply timing fit rules, and return report table."""
    if not os.path.exists(output_audio_dir):
        os.makedirs(output_audio_dir, exist_ok=True)

    tts = EdgeTTSEngine()
    voice = project.settings.get("voice", "en-US-AndrewNeural")
    rate = project.settings.get("voice_rate", "-4%")
    pitch = project.settings.get("voice_pitch", "+0Hz")
    results = []

    for seg in project.segments:
        clip_duration = seg.visual.end - seg.visual.start
        if clip_duration <= 0:
            clip_duration = 5.0

        audio_path = os.path.join(output_audio_dir, f"segment_{seg.id}.wav")
        narration = seg.narration or "Scene narration placeholder."

        # Synthesize audio
        audio_duration = await tts.synthesize(
            narration, audio_path, voice=voice, rate=rate, pitch=pitch)
        strategy = "normal"

        # Check if audio is longer than clip
        retries = 0
        while audio_duration > clip_duration and retries < 2 and llm_provider and seg.narration:
            logger.info(f"Segment {seg.id}: Audio duration ({audio_duration:.2f}s) > clip duration ({clip_duration:.2f}s). Requesting shorter narration (retry {retries+1})")
            prompt = f"Rewrite this anime recap narration to be shorter (max {int(clip_duration * 2.0)} words), keeping the core message:\n\n{seg.narration}"
            try:
                shorter_narration = llm_provider.generate_text(prompt, system_prompt="You are a precise anime script editor.")
                if shorter_narration.strip():
                    seg.narration = shorter_narration.strip()
                    audio_duration = await tts.synthesize(seg.narration, audio_path, voice=voice)
                    strategy = f"llm_shorten_retry_{retries+1}"
            except Exception as e:
                logger.warning(f"LLM shorten failed: {e}")
            retries += 1

        # If still longer, slow clip (min 0.85x speed -> factor = audio_duration / clip_duration)
        if audio_duration > clip_duration:
            speed_factor = clip_duration / audio_duration
            if speed_factor >= 0.85:
                strategy = f"slow_clip_{round(speed_factor, 2)}x"
                # Clip duration effectively extends to match audio duration
                seg.visual.end = seg.visual.start + audio_duration
                clip_duration = audio_duration
            else:
                strategy = "freeze_last_frame"
                # Extend clip by freezing last frame (audio duration matches clip duration via freeze)
                seg.visual.end = seg.visual.start + audio_duration
                clip_duration = audio_duration

        seg.audio.file = audio_path
        seg.audio.duration = round(audio_duration, 3)

        results.append({
            "id": seg.id,
            "clip_duration": round(clip_duration, 3),
            "audio_duration": round(audio_duration, 3),
            "strategy": strategy
        })

    return results
