"""Speech-to-text filler and pause detection."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

FILLERS = {
    "um", "uh", "erm", "hmm", "like", "you know", "i mean",
    "sort of", "kind of", "actually", "basically", "literally",
}


@dataclass
class FillerHit:
    start: float
    end: float
    word: str
    confidence: float


def detect_fillers(audio_path: str, model_size: str = "base") -> List[FillerHit]:
    """Transcribe with word timestamps and return filler-word spans."""
    from core.transcribe import _ensure_av_compatibility
    from faster_whisper import WhisperModel

    _ensure_av_compatibility()
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(audio_path, word_timestamps=True)
    hits: List[FillerHit] = []
    for segment in segments:
        for word in segment.words or []:
            cleaned = re.sub(r"[^a-z' ]", "", word.word.lower()).strip()
            if cleaned in FILLERS:
                hits.append(FillerHit(
                    start=float(word.start), end=float(word.end),
                    word=cleaned, confidence=float(word.probability or 0.0)))
    return hits
