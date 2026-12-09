"""Audio stem separation boundary and professional mix policy."""
from __future__ import annotations

import shlex
import sys
import subprocess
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
