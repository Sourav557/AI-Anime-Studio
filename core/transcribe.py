"""Transcription module using faster-whisper and ffmpeg audio extraction."""
import inspect
import logging
import os
import subprocess
from typing import Any, Callable, Dict, List, Optional


from core.ffmpeg_utils import probe, tool_path, FFmpegError
from core.cache import get_cache_key, get_cached_result, set_cached_result
from core.project import Dialogue

logger = logging.getLogger(__name__)


def _ensure_av_compatibility() -> None:
    """faster-whisper passes metadata_errors, removed by av 19."""
    import av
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
        tool_path("ffmpeg"),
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
            check=True, timeout=600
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

    import tempfile
    fd, wav_path = tempfile.mkstemp(suffix=".wav", prefix="transcribe_")
    os.close(fd)
    try:
        extract_audio(video_path, wav_path)
        if on_progress:
            on_progress(30.0)

        logger.info(f"Loading faster-whisper model '{model_size}' on {device} ({compute_type})")
        _ensure_av_compatibility()
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Transcription requires faster-whisper. Install it with: "
                "pip install faster-whisper") from exc
        # Cap CPU threads so transcription does not starve the UI/render
        # jobs on the target 8-core laptop.
        cpu_threads = max(1, min(8, (os.cpu_count() or 4) - 1))
        model = WhisperModel(
            model_size, device=device, compute_type=compute_type,
            cpu_threads=cpu_threads)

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

    except FFmpegError:
        raise
    except Exception as e:
        # Never disguise failure as silence: an empty transcript would be
        # cached and the script stage would invent narration from nothing.
        raise RuntimeError(
            f"Transcription failed for {video_path}: {e}") from e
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
                # Attach to the nearest segment in time, not always the
                # first (which poisoned the opening segment's dialogue).
                matched_seg = min(
                    segments,
                    key=lambda seg: min(
                        abs(d_start - seg.visual.start),
                        abs(d_start - seg.visual.end)))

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
        # Cache key covers only inputs that change the transcript, not the
        # whole settings dict (voice/LLM changes used to invalidate it).
        cache_settings = {
            key: settings.get(key)
            for key in ("whisper_model", "whisper_device", "language")
        }
        cache_key = get_cache_key(video_path, cache_settings)
        from core.paths import data_dir
        cache_dir = os.path.join(data_dir(), "transcribe_cache")
        dialogues = get_cached_result(cache_dir, cache_key)
        if dialogues is None:
            dialogues = transcribe_video(
                video_path,
                model_size=str(settings.get("whisper_model") or "small"),
                device=str(settings.get("whisper_device") or "cpu"),
                language=settings.get("language") or None)
            # Only successful transcripts are cached (failures raise above).
            set_cached_result(cache_dir, cache_key, dialogues)
        attach_dialogue_to_segments(segments, dialogues)
        if on_progress:
            on_progress(index / total * 100.0)
    return project
