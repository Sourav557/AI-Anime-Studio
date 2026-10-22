"""Long video render module with video processing, audio ducking, and concatenation."""
import logging
import os
from typing import Any, Callable, Dict, List, Optional

from core.ffmpeg_utils import run_ffmpeg, probe, FFmpegError
from core.project import Project, Segment

logger = logging.getLogger(__name__)

def render_long_video(
    project: Project,
    output_path: str,
    bgm_path: Optional[str] = None,
    on_progress: Optional[Callable[[float], None]] = None
) -> None:
    """Render final long recap video from segments, TTS audio, and background music."""
    if not project.segments:
        raise ValueError("Project has no segments to render.")

    temp_segment_files = []
    total_segs = len(project.segments)

    for idx, seg in enumerate(project.segments):
        seg_out = f"samples/audio/seg_render_{seg.id}.mp4"
        temp_segment_files.append(seg_out)

        clip_path = seg.visual.file
        if not clip_path or not os.path.exists(clip_path):
            raise FileNotFoundError(f"Segment {seg.id} visual source file not found: {clip_path}")

        start = seg.visual.start
        end = seg.visual.end
        duration = end - start
        audio_file = seg.audio.file
        audio_duration = seg.audio.duration or duration

        # Build FFmpeg filtergraph for single segment
        # Video: trim/setpts, scale to 1080p (1920x1080)
        # Audio: mix narration + original video audio with sidechain compression (ducking) + optional bgm

        has_tts = audio_file and os.path.exists(audio_file)

        if has_tts:
            # Complex filter for audio ducking: original audio sidechain compressed by narration
            # [0:a]original audio, [1:a]narration tts
            filter_complex = (
                f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=25[v];"
                f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[orig];"
                f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo[narr];"
                f"[orig][narr]sidechaincompress=threshold=0.1:ratio=4:attack=5:release=250[ducked];"
                f"[ducked][narr]amix=inputs=2:weights=1 1[a]"
            )
            args = [
                "-i", clip_path,
                "-i", audio_file,
                "-filter_complex", filter_complex,
                "-map", "[v]",
                "-map", "[a]",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "192k",
                "-t", str(max(duration, audio_duration)),
                seg_out
            ]
        else:
            filter_complex = (
                f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=25[v];"
                f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a]"
            )
            args = [
                "-i", clip_path,
                "-filter_complex", filter_complex,
                "-map", "[v]",
                "-map", "[a]",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "192k",
                "-t", str(duration),
                seg_out
            ]

        logger.info(f"Rendering segment {seg.id}/{total_segs}")
        run_ffmpeg(args)

        if on_progress:
            on_progress(((idx + 1) / total_segs) * 80.0)

    # Concat all segments using concat demuxer
    list_file_path = "samples/audio/concat_list.txt"
    with open(list_file_path, "w", encoding="utf-8") as f:
        for sf in temp_segment_files:
            abs_sf = os.path.abspath(sf).replace("\\", "/")
            f.write(f"file '{abs_sf}'\n")

    concat_args = [
        "-f", "concat",
        "-safe", "0",
        "-i", list_file_path,
        "-c", "copy",
        output_path
    ]

    logger.info(f"Concatenating {len(temp_segment_files)} rendered segments into {output_path}")
    run_ffmpeg(concat_args)

    # Cleanup temp files
    for sf in temp_segment_files:
        if os.path.exists(sf):
            try:
                os.remove(sf)
            except OSError:
                pass
    if os.path.exists(list_file_path):
        try:
            os.remove(list_file_path)
        except OSError:
            pass

    if on_progress:
        on_progress(100.0)
    logger.info(f"Render complete: {output_path}")
