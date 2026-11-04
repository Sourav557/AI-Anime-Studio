"""Commercial audio mastering chain for narration clips."""
from __future__ import annotations

import os
from typing import Optional

from core.ffmpeg_utils import probe, run_ffmpeg


def master_audio(
    source: str,
    output: str,
    target_lufs: float = -16.0,
    true_peak: float = -1.5,
) -> str:
    """Apply a speech mastering chain and return the output path."""
    if not os.path.exists(source):
        raise FileNotFoundError(source)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    filters = (
        "highpass=f=80,"
        "acompressor=threshold=-18dB:ratio=3:attack=5:release=80,"
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA=11"
    )
    run_ffmpeg([
        "-i", source,
        "-af", filters,
        "-ar", "48000",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        "-y", output,
    ])
    info = probe(output)
    if not info.get("duration"):
        raise RuntimeError(f"Mastered audio is invalid: {output}")
    return output
