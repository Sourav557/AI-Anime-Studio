"""Edge-TTS implementation of TTSEngine."""
import asyncio
import os
import edge_tts
from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe

class EdgeTTSEngine(TTSEngine):
    async def synthesize(
        self,
        text: str,
        output_path: str,
        voice: str = "en-US-AndrewNeural",
        rate: str = "-4%",
        pitch: str = "+0Hz",
        style: str = "documentary",
    ) -> float:
        if not text.strip():
            # Create a silent short audio or empty wav
            text = "..."

        communicate = edge_tts.Communicate(
            text, voice, rate=rate, pitch=pitch)
        await communicate.save(output_path)

        if os.path.exists(output_path):
            info = probe(output_path)
            return float(info["duration"])
        return 0.0
