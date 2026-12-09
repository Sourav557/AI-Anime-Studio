"""Transcription module using faster-whisper and ffmpeg audio extraction."""
import inspect
import logging
import os
import subprocess
from typing import Any, Callable, Dict, List, Optional

import av
from faster_whisper import WhisperModel

from core.ffmpeg_utils import probe, FFmpegError
from core.cache import get_cache_key, get_cached_result, set_cached_result
from core.project import Dialogue

logger = logging.getLogger(__name__)


def _ensure_av_compatibility() -> None:
    """faster-whisper passes metadata_errors, removed by av 19."""
    try:
        parameters = inspect.signature(av.open).parameters
    except (TypeError, ValueError):
        parameters = {}
    if "metadata_errors" in parameters:
        return
    original = av.open

    def compatible_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return original(*args, **kwargs)

    av.open = compatible_open

def extract_audio(video_path: str, wav_path: str) -> None:
    """Extract 16kHz mono WAV audio from video using ffmpeg."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        wav_path
    ]
    try:
        subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True
        )
    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"Failed to extract audio from {video_path}", e.stderr)

def transcribe_video(
    video_path: str,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    on_progress: Optional[Callable[[float], None]] = None,
    language: Optional[str] = None,
    beam_size: int = 1,
    vad_filter: bool = False,
) -> List[Dict[str, Any]]:
    """Transcribe video using faster-whisper and return word-level timestamps."""
    info = probe(video_path)
    if not info["has_audio"]:
        logger.info(f"Video {video_path} has no audio track. Returning empty transcript.")
        return []

    wav_path = video_path + ".temp16k.wav"
    try:
        extract_audio(video_path, wav_path)
        if on_progress:
            on_progress(30.0)

        logger.info(f"Loading faster-whisper model '{model_size}' on {device} ({compute_type})")
        _ensure_av_compatibility()
        model = WhisperModel(model_size, device=device, compute_type=compute_type)

        if on_progress:
            on_progress(50.0)

        segments_gen, _ = model.transcribe(
            wav_path, word_timestamps=True, beam_size=beam_size,
            language=language, vad_filter=vad_filter,
            condition_on_previous_text=False)

        dialogues = []
        for segment in segments_gen:
            if segment.words:
                for word in segment.words:
                    dialogues.append({
                        "start": round(word.start, 3),
                        "end": round(word.end, 3),
                        "text": word.word.strip()
                    })
            else:
                dialogues.append({
                    "start": round(segment.start, 3),
                    "end": round(segment.end, 3),
                    "text": segment.text.strip()
                })

        if on_progress:
            on_progress(100.0)

        return dialogues

    except Exception as e:
        # Fallback for empty/silent audio where whisper might raise EOF or metadata error
        logger.warning(f"Whisper transcription encountered issue: {e}. Returning empty dialogue.")
        return []
    finally:
        if os.path.exists(wav_path):
            try:
                os.remove(wav_path)
            except OSError:
                pass

def attach_dialogue_to_segments(segments: List[Any], dialogues: List[Dict[str, Any]]) -> List[Any]:
    """Attach dialogue items to the segment they overlap based on start/end times."""
    for seg in segments:
        seg.dialogue = []

    for d in dialogues:
        d_start = d["start"]
        d_end = d["end"]
        d_text = d["text"]

        matched_seg = None
        max_overlap = 0.0

        for seg in segments:
            s_start = seg.visual.start
            s_end = seg.visual.end

            overlap_start = max(d_start, s_start)
            overlap_end = min(d_end, s_end)
            overlap = max(0.0, overlap_end - overlap_start)

            if overlap > max_overlap:
                max_overlap = overlap
                matched_seg = seg

        if not matched_seg and segments:
            for seg in segments:
                if seg.visual.start <= d_start <= seg.visual.end:
                    matched_seg = seg
                    break
            if not matched_seg:
                matched_seg = segments[0]

        if matched_seg:
            matched_seg.dialogue.append(Dialogue(start=d_start, end=d_end, text=d_text))

    return segments


def transcribe_project_segments(project, on_progress: Optional[Callable[[float], None]] = None):
    """Transcribe each distinct video source once and attach dialogue to its own segments."""
    groups: Dict[str, List[Any]] = {}
    for seg in project.segments:
        if seg.visual.type == "clip" and seg.visual.file:
            groups.setdefault(seg.visual.file, []).append(seg)
    if not groups:
        raise ValueError("No video segments to transcribe.")
    total = len(groups)
    for index, (video_path, segments) in enumerate(groups.items(), start=1):
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Source video not found: {video_path}")
        settings = project.settings
        cache_key = get_cache_key(video_path, settings)
        dialogues = get_cached_result("logs/cache", cache_key)
        if dialogues is None:
            dialogues = transcribe_video(video_path)
            set_cached_result("logs/cache", cache_key, dialogues)
        attach_dialogue_to_segments(segments, dialogues)
        if on_progress:
            on_progress(index / total * 100.0)
    return project
