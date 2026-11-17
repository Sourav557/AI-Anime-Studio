"""Source-audio tempo detection for the rhythm plan."""
from __future__ import annotations

import os
import tempfile
import wave
from typing import Any, Dict, List

import numpy as np

from core.ffmpeg_utils import run_ffmpeg


def estimate_bpm(samples: np.ndarray, sample_rate: int) -> Dict[str, Any]:
    if samples.size < sample_rate // 2:
        return {"bpm": None, "confidence": 0.0, "beat_times": []}
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    frame = max(256, int(sample_rate * 0.04))
    hop = max(128, frame // 2)
    if samples.size < frame:
        return {"bpm": None, "confidence": 0.0, "beat_times": []}
    frames = 1 + (samples.size - frame) // hop
    energy = np.empty(frames)
    for index in range(frames):
        chunk = samples[index * hop:index * hop + frame]
        energy[index] = float(np.sqrt(np.mean(chunk * chunk)))
    onset = np.maximum(0.0, np.diff(energy))
    if onset.max() <= 0:
        return {"bpm": None, "confidence": 0.0, "beat_times": []}
    onset = onset / onset.max()
    min_lag = max(1, int(sample_rate / hop * 60 / 180))
    max_lag = int(sample_rate / hop * 60 / 60)
    max_lag = min(max_lag, onset.size - 1)
    if max_lag <= min_lag:
        return {"bpm": None, "confidence": 0.0, "beat_times": []}
    scores = []
    for lag in range(min_lag, max_lag + 1):
        scores.append(float(np.dot(onset[:-lag], onset[lag:])))
    scores = np.asarray(scores)
    best = int(scores.argmax())
    lag = min_lag + best
    bpm = 60.0 * sample_rate / (hop * lag)
    while bpm < 70:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    confidence = float(scores[best] / (scores.sum() + 1e-9))
    threshold = max(0.2, float(onset.mean() + onset.std()))
    peaks = [
        index * hop / sample_rate
        for index in range(1, onset.size - 1)
        if onset[index] >= threshold
        and onset[index] >= onset[index - 1]
        and onset[index] >= onset[index + 1]
    ]
    beat_times = []
    for time_value in peaks:
        if not beat_times or time_value - beat_times[-1] >= 0.20:
            beat_times.append(round(float(time_value), 3))
    return {
        "bpm": round(float(bpm), 2),
        "confidence": round(min(1.0, confidence * 8), 3),
        "beat_times": beat_times[:240],
    }


def _decode_audio(path: str, start: float, duration: float,
                  destination: str) -> str:
    run_ffmpeg([
        "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.2, duration):.3f}",
        "-i", path, "-vn", "-ac", "1", "-ar", "22050",
        "-f", "wav", "-y", destination])
    return destination


def _read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError("Expected 16-bit PCM.")
    data = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels)
    return data, rate


def detect_source_audio(project, timeline, max_seconds: float = 120.0
                        ) -> Dict[str, Any]:
    audio_clips = [clip for clip in timeline.clips
                   if clip.role == "audio" and clip.source_path
                   and os.path.exists(clip.source_path)]
    if not audio_clips:
        return {"bpm": None, "confidence": 0.0, "beat_times": [],
                "source": "", "reason": "no audio clips"}
    # Prefer a music bus clip, then the longest audio clip.
    audio_clips.sort(
        key=lambda clip: (getattr(clip, "audio_bus", "") == "music",
                          clip.duration), reverse=True)
    clip = audio_clips[0]
    duration = min(float(clip.duration), max(0.2, max_seconds))
    directory = tempfile.mkdtemp(prefix="agent_beats_")
    wav_path = os.path.join(directory, "audio.wav")
    try:
        _decode_audio(clip.source_path, clip.in_point, duration, wav_path)
        samples, rate = _read_wav(wav_path)
        result = estimate_bpm(samples, rate)
        result.update({
            "source": clip.source_path,
            "source_bus": getattr(clip, "audio_bus", "dialogue"),
            "analyzed_seconds": round(duration, 2),
        })
        return result
    finally:
        import shutil
        shutil.rmtree(directory, ignore_errors=True)
