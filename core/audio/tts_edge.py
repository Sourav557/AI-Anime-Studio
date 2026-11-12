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

        last_error = None
        for attempt in range(2):
            try:
                communicate = edge_tts.Communicate(
                    text, voice, rate=rate, pitch=pitch)
                await communicate.save(output_path)
                if os.path.exists(output_path) and os.path.getsize(output_path) > 512:
                    info = probe(output_path)
                    if info.get("duration"):
                        return float(info["duration"])
                raise RuntimeError("No audio was returned by Edge TTS")
            except Exception as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.35)
        raise RuntimeError(str(last_error))
