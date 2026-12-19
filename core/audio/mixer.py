"""TTS and timing-fit rendering module matching CLAUDE.md quality rules."""
import asyncio
import logging
import os
import tempfile
from typing import Any, Callable, Dict, List, Optional

from core.ai.base import LLMProvider
from core.audio.mastering import master_audio
from core.audio.voice_profile import (
    apply_pronunciation,
    get_voice_profile,
    normalize_voice_for_provider,
    profile_for_segment,
)
from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import Project, Segment

logger = logging.getLogger(__name__)


def _rewrite_preserves_meaning(original: str, candidate: str) -> bool:
    """Reject generic shrink rewrites that drop the original story content."""
    import re
    stop = {"the", "a", "an", "and", "to", "of", "in", "on", "for",
            "his", "her", "he", "she", "it", "is", "was", "with"}
    def words(text):
        return {word for word in re.findall(r"[a-z']+", text.lower())
                if word not in stop}
    before = words(original)
    after = words(candidate)
    if not before or not after:
        return False
    return len(before & after) / len(before) >= 0.35

async def process_segment_audio_and_timing(
    project: Project,
    llm_provider: Optional[LLMProvider] = None,
    output_audio_dir: Optional[str] = None,
    on_progress: Optional[Callable[[float], None]] = None,
    parallel: bool = False,
) -> List[Dict[str, Any]]:
    """Synthesize TTS audio per segment, apply timing fit rules, and return report table."""
    if output_audio_dir is None:
        bases = [
            os.path.join(__import__("core.paths", fromlist=["data_dir"]).data_dir(),
                         "audio"),
            os.path.join(tempfile.gettempdir(), "AnimeAIStudioData", "audio"),
            os.path.join(os.getcwd(), "runtime_audio"),
        ]
        for candidate in bases:
            try:
                os.makedirs(candidate, exist_ok=True)
                probe_path = os.path.join(candidate, ".write_test")
                with open(probe_path, "w", encoding="utf-8") as handle:
                    handle.write("ok")
                os.remove(probe_path)
                output_audio_dir = candidate
                break
            except OSError:
                continue
        if output_audio_dir is None:
            raise RuntimeError("No writable audio directory is available.")
    output_audio_dir = os.path.abspath(output_audio_dir)
    os.makedirs(output_audio_dir, exist_ok=True)

    if parallel and len(project.segments) >= 4:
        try:
            import ctypes
            class _Mem(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            mem = _Mem(); mem.dwLength = ctypes.sizeof(_Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
            if mem.ullAvailPhys < 3 * 1024 ** 3:
                parallel = False
        except Exception:
            pass
    if parallel and len(project.segments) >= 4:
        import copy
        chunks = [project.segments[index::2]
                  for index in range(2)]
        async def run_chunk(index, chunk):
            child = copy.deepcopy(project)
            child.segments = chunk
            return await process_segment_audio_and_timing(
                child, None, os.path.join(output_audio_dir, f"chunk_{index}"))
        gathered = await asyncio.gather(
            *(run_chunk(index, chunk) for index, chunk in enumerate(chunks)))
        by_id = {}
        for rows in gathered:
            for row in rows:
                by_id[row["id"]] = row
        for segment in project.segments:
            source = next((item for item in
                           (seg for chunk in chunks for seg in chunk)
                           if item.id == segment.id), None)
            if source is not None:
                segment.audio = copy.deepcopy(source.audio)
        if on_progress:
            on_progress(100.0)
        return [by_id[seg.id] for seg in project.segments if seg.id in by_id]

    empty = [seg.id for seg in project.segments
             if not (seg.narration or "").strip()]
    if empty:
        raise ValueError(
            f"Segments {empty[:8]} have no narration text. Generate or "
            "write the script first; refusing to synthesize placeholder "
            "narration into the final video.")
    from core.audio.tts_factory import build_tts_engine, default_tts_provider
    tts = build_tts_engine(project)
    base_profile = get_voice_profile(project)
    effective_provider = str(
        project.settings.get("tts_provider")
        or (base_profile.get("provider")
            if base_profile.get("provider") != "edge" else None)
        or default_tts_provider(project)).lower()
    # Per-project audio dir: segment ids repeat across projects, and the
    # old shared segment_{id}.wav names let projects overwrite each
    # other's narration.
    import hashlib as _hashlib
    import re as _re
    project_key = _hashlib.sha1(
        (project.name + "|" + "|".join(project.source_files)).encode()
    ).hexdigest()[:10]
    safe_name = _re.sub(r"[^A-Za-z0-9_-]+", "_", project.name)[:40] or "project"
    output_audio_dir = os.path.join(
        output_audio_dir, f"{safe_name}_{project_key}")
    os.makedirs(output_audio_dir, exist_ok=True)
    results = []

    total = max(1, len(project.segments))
    for index, seg in enumerate(project.segments, start=1):
        if on_progress:
            on_progress((index - 1) / total * 100.0)
        profile = profile_for_segment(project, seg, base_profile)
        voice = normalize_voice_for_provider(
            effective_provider, profile.get("voice", ""))
        rate = profile.get("rate", "-4%")
        pitch = profile.get("pitch", "+0Hz")
        style = profile.get("style", "documentary")
        pronunciation = profile.get("pronunciation") or {}
        master = bool(profile.get("master", True))
        clip_duration = seg.visual.end - seg.visual.start
        if clip_duration <= 0:
            clip_duration = 5.0

        narration = seg.narration
        # Content-addressed cache: unchanged text/voice/provider reuses
        # the existing synthesis instead of re-running TTS every time.
        import hashlib as _hl
        cache_key = _hl.sha1(
            f"{effective_provider}|{voice}|{profile.get('rate')}|"
            f"{apply_pronunciation(narration, pronunciation)}".encode()
        ).hexdigest()[:12]
        audio_path = os.path.join(
            output_audio_dir, f"segment_{seg.id}_{cache_key}.wav")

        # Synthesize audio
        spoken_text = apply_pronunciation(narration, pronunciation)
        if os.path.exists(audio_path) and os.path.getsize(audio_path) > 0:
            audio_duration = float(probe(audio_path).get("duration", 0.0))
        else:
            audio_duration = await tts.synthesize(
                spoken_text, audio_path, voice=voice, rate=rate,
                pitch=pitch, style=style)
        strategy = "normal"

        # Check if audio is longer than clip
        retries = 0
        while audio_duration > clip_duration and retries < 2 and llm_provider and seg.narration:
            logger.info(f"Segment {seg.id}: Audio duration ({audio_duration:.2f}s) > clip duration ({clip_duration:.2f}s). Requesting shorter narration (retry {retries+1})")
            prompt = f"Rewrite this anime recap narration to be shorter (max {int(clip_duration * 2.0)} words), keeping the core message:\n\n{seg.narration}"
            try:
                shorter_narration = llm_provider.generate_text(prompt, system_prompt="You are a precise anime script editor.")
                from core.ai.script import _clean_narration
                cleaned_rewrite = _clean_narration(shorter_narration) \
                    if shorter_narration.strip() else ""
                if cleaned_rewrite and _rewrite_preserves_meaning(
                        narration, cleaned_rewrite):
                    seg.narration = cleaned_rewrite
                    audio_duration = await tts.synthesize(
                        seg.narration, audio_path, voice=voice,
                        rate=rate, pitch=pitch, style=style)
                    strategy = f"llm_shorten_retry_{retries+1}"
            except Exception as e:
                logger.warning(f"LLM shorten failed: {e}")
            retries += 1

        # If still longer, slow clip (min 0.85x speed -> factor = audio_duration / clip_duration)
        if audio_duration > clip_duration:
            speed_factor = clip_duration / audio_duration
            if speed_factor >= 0.85:
                strategy = f"slow_clip_{round(speed_factor, 2)}x"
                # Clip duration effectively extends to match audio duration
                seg.visual.end = seg.visual.start + audio_duration
                clip_duration = audio_duration
            else:
                strategy = "freeze_last_frame"
                # Extend clip by freezing last frame (audio duration matches clip duration via freeze)
                seg.visual.end = seg.visual.start + audio_duration
                clip_duration = audio_duration

        final_path = audio_path
        if master:
            final_path = os.path.join(
                output_audio_dir, f"segment_{seg.id}_{cache_key}_master.wav")
            master_audio(audio_path, final_path)
            audio_duration = float(probe(final_path).get("duration", audio_duration))

        seg.audio.file = final_path
        seg.audio.duration = round(audio_duration, 3)

        results.append({
            "id": seg.id,
            "clip_duration": round(clip_duration, 3),
            "audio_duration": round(audio_duration, 3),
            "strategy": strategy
        })
        if on_progress:
            on_progress(index / total * 100.0)

    return results
