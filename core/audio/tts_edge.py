"""Edge-TTS implementation of TTSEngine."""
import asyncio
import os
import edge_tts
from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe

class EdgeTTSEngine(TTSEngine):
    async def synthesize(self, text: str, output_path: str, voice: str = "en-US-ChristopherNeural") -> float:
        if not text.strip():
            # Create a silent short audio or empty wav
            text = "..."

        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(output_path)

        if os.path.exists(output_path):
            info = probe(output_path)
            return float(info["duration"])
        return 0.0
