"""Audio stem separation boundary and professional mix policy."""
from __future__ import annotations

import shlex
import sys
import subprocess
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class MixPolicy:
    dialogue_db: float = -60.0
    music_db: float = -21.0
    sfx_db: float = -15.0
    master_lufs: float = -14.0


def stem_command(command: str, source: str, out_dir: str) -> str:
    """Run an external Demucs/TIGER-compatible separator."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    argv = shlex.split(command) + [source, "-o", str(out)]
    result = subprocess.run(argv, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "stem separator failed")
    return str(out)


def mix_policy(dialogue_muted: bool = True) -> MixPolicy:
    return MixPolicy(dialogue_db=-60.0 if dialogue_muted else -18.0)


def separate_vocals(source: str, out_dir: str,
                    model: str = "htdemucs") -> dict:
    """Separate dialogue from the music/SFX bed with Demucs."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, "-m", "demucs", "--two-stems=vocals",
            "-n", model, "-o", str(out), source]
    result = subprocess.run(argv, capture_output=True, text=True,
                            check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Demucs failed")
    stem = out / model / Path(source).stem
    return {"vocals": str(stem / "vocals.wav"),
            "bed": str(stem / "no_vocals.wav")}


def attach_bed(timeline, source_video: str, out_dir: str,
               volume: float = 0.12, max_seconds: float = 90.0) -> str:
    """Separate the non-vocal bed and attach it under narration."""
    from core.editor.model import TimelineClip
    from core.ffmpeg_utils import run_ffmpeg
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    wav = out / "source_bed.wav"
    run_ffmpeg(["-y", "-ss", "0", "-t", str(max_seconds),
                "-i", source_video, "-vn", "-ac", "2", "-ar", "44100",
                str(wav)])
    stems = separate_vocals(str(wav), str(out / "stems"))
    bed = stems["bed"]
    from core.ffmpeg_utils import probe
    duration = min(float(timeline.duration),
                   float(probe(bed).get("duration", 0.0) or 0.0))
    if duration <= 0.1:
        raise RuntimeError("Demucs bed has no usable duration")
    timeline.add(TimelineClip(
        bed, 0.0, duration, track=2, media_type="audio", role="audio",
        name="Music / SFX bed", audio_bus="music", volume=volume,
        duck=True, duck_level=0.18))
    timeline._sort()
    return bed
