"""Preview-only audio mix for the Assemble playback clock."""
from __future__ import annotations

import os

from core.editor.audio_curve import volume_expression
from core.editor.inspector import audio_chain_filters, segments_valid
from core.editor.model import Timeline
from core.ffmpeg_utils import probe, run_ffmpeg


def render_preview_audio(timeline: Timeline, start: float, end: float,
                         output_path: str) -> str:
    """Mix the Audio track from `start` to `end` into a PCM WAV."""
    start = max(0.0, float(start))
    end = max(start + 0.05, float(end))
    clips = []
    if 2 in timeline.muted_tracks or (
            getattr(timeline, "solo_tracks", set())
            and 2 not in timeline.solo_tracks):
        raise ValueError("The Audio track is muted.")
    for clip in timeline.clips:
        if clip.role != "audio" or not clip.source_path:
            continue
        visible_start = max(start, clip.start)
        visible_end = min(end, clip.end)
        if visible_end <= visible_start:
            continue
        source_start = clip.in_point + (visible_start - clip.start) * max(0.05, clip.speed)
        duration = visible_end - visible_start
        try:
            source_duration = float(probe(clip.source_path).get("duration", 0))
        except Exception:
            source_duration = 0.0
        if source_duration:
            duration = min(duration, max(0.0, source_duration - source_start))
        if duration <= 0.02:
            continue
        delay = int((visible_start - start) * 1000)
        offset = visible_start - clip.start
        curve = [
            {"time": max(0.0, float(k.get("time", 0.0)) - offset),
             "value": float(k.get("value", clip.volume))}
            for k in clip.volume_keyframes]
        clips.append((clip, source_start, duration, delay, curve))
    if not clips:
        raise ValueError("No audible clips in this range.")

    inputs = []
    filters = []
    labels = []
    for index, (clip, source_start, duration, delay, curve) in enumerate(clips):
        inputs += ["-i", clip.source_path]
        label = f"a{index + 1}"
        gain = volume_expression(curve, duration, clip.volume)
        # Inspector audio chain (fades/pan/denoise/normalize/atempo).
        # Speed-ramp segments preview at average speed; export renders
        # the exact segments.
        chain = audio_chain_filters(clip, duration)
        if segments_valid(getattr(clip, "speed_segments", []) or []):
            from core.editor.inspector import atempo_chain
            chain = atempo_chain(float(clip.speed or 1.0)) + chain
        chain_text = ("," + ",".join(chain)) if chain else ""
        consumed = duration * max(0.1, min(4.0, float(clip.speed or 1.0)))
        filters.append(
            f"[{index}:a]atrim=start={max(0.0, source_start):.3f}:"
            f"end={max(0.0, source_start) + consumed:.3f},"
            f"asetpts=PTS-STARTPTS{chain_text},adelay={delay}|{delay},"
            f"volume='{gain}':eval=frame[{label}]")
        labels.append(label)
    if len(labels) == 1:
        filters.append(f"[{labels[0]}]anull[aout]")
    else:
        filters.append(
            "".join(f"[{label}]" for label in labels) +
            f"amix=inputs={len(labels)}:normalize=0[aout]")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    run_ffmpeg(inputs + [
        "-filter_complex", ";".join(filters), "-map", "[aout]",
        "-t", f"{end - start:.3f}", "-ar", "48000", "-ac", "1",
        "-c:a", "pcm_s16le", "-y", output_path])
    return output_path
