"""TTS engine base interface."""
import abc

class TTSEngine(abc.ABC):
    @abc.abstractmethod
    async def synthesize(self, text: str, output_path: str, voice: str = "en-US-ChristopherNeural") -> float:
        """Synthesize text to speech audio file and return measured duration."""
        pass
