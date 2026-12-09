"""Audio finishing primitives: continuity, room tone and mastering filters."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.editor.model import TimelineClip


def dialogue_gaps(timeline, minimum: float = 0.05) -> List[Tuple[float, float]]:
    clips = sorted(
        (clip for clip in timeline.clips
         if clip.role == "audio" and clip.audio_bus in ("dialogue", "voice")),
        key=lambda clip: (clip.start, clip.id))
    gaps = []
    for previous, current in zip(clips, clips[1:]):
        gap = float(current.start) - float(previous.end)
        if gap > minimum:
            gaps.append((float(previous.end), float(current.start)))
    return gaps


def close_dialogue_gaps(timeline, maximum: float = 1.5) -> int:
    """Extend the earlier narration tail to the next onset where safe."""
    clips = sorted(
        (clip for clip in timeline.clips
         if clip.role == "audio" and clip.audio_bus in ("dialogue", "voice")),
        key=lambda clip: (clip.start, clip.id))
    changed = 0
    for previous, current in zip(clips, clips[1:]):
        gap = float(current.start) - float(previous.end)
        if 0.0 < gap <= maximum:
            previous.duration = max(previous.duration,
                                    current.start - previous.start - 0.02)
            changed += 1
    return changed


def mastering_chain(target_lufs: float = -14.0,
                    true_peak: float = -1.5,
                    denoise: bool = False) -> str:
    filters = [
        "highpass=f=80",
        "acompressor=threshold=-18dB:ratio=3:attack=5:release=80",
    ]
    if denoise:
        filters.append("afftdn=nf=-25")
    filters.append(
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA=11")
    filters.append("alimiter=limit=0.95")
    return ",".join(filters)


def room_tone_volume(music_volume: float = 0.08) -> float:
    """Low-level bed used under cuts; never competes with narration."""
    return max(0.02, min(0.12, float(music_volume)))


@dataclass
class AudioReport:
    gaps: int
    gap_seconds: float
    dialogue_clips: int
    music_beds: int
    sfx_clips: int

    def as_dict(self) -> dict:
        return {
            "gaps": self.gaps,
            "gap_seconds": round(self.gap_seconds, 3),
            "dialogue_clips": self.dialogue_clips,
            "music_beds": self.music_beds,
            "sfx_clips": self.sfx_clips,
        }


def audio_report(timeline) -> AudioReport:
    gaps = dialogue_gaps(timeline)
    return AudioReport(
        gaps=len(gaps),
        gap_seconds=sum(end - start for start, end in gaps),
        dialogue_clips=sum(
            1 for clip in timeline.clips
            if clip.role == "audio" and clip.audio_bus in ("dialogue", "voice")),
        music_beds=sum(
            1 for clip in timeline.clips
            if clip.role == "audio" and clip.audio_bus == "music"),
        sfx_clips=sum(
            1 for clip in timeline.clips
            if clip.role == "audio" and clip.audio_bus == "effects"),
    )
