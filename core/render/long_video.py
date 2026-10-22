"""Long video and comic video render module."""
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

        has_tts = audio_file and os.path.exists(audio_file)

        if has_tts:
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

def render_comic_video(
    project: Project,
    output_path: str,
    on_progress: Optional[Callable[[float], None]] = None
) -> None:
    """Render final comic recap video applying Ken Burns pan/zoom effect to image segments."""
    if not project.segments:
        raise ValueError("Project has no segments to render.")

    temp_segment_files = []
    total_segs = len(project.segments)

    for idx, seg in enumerate(project.segments):
        seg_out = f"samples/audio/comic_seg_{seg.id}.mp4"
        temp_segment_files.append(seg_out)

        image_path = seg.visual.file
        if not image_path or not os.path.exists(image_path):
            raise FileNotFoundError(f"Segment {seg.id} image file not found: {image_path}")

        audio_file = seg.audio.file
        duration = seg.audio.duration or 5.0

        fps = 25
        total_frames = int(duration * fps)

        filter_complex = (
            f"[0:v]scale=2880:1620,zoompan=z='min(zoom+0.0015,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1920x1080:fps={fps}[v];"
            f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo[a]"
        )

        has_audio = audio_file and os.path.exists(audio_file)
        if not has_audio:
            audio_path = f"samples/audio/silent_{seg.id}.wav"
            run_ffmpeg(["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:duration={duration}", audio_path])
            audio_file = audio_path

        args = [
            "-loop", "1",
            "-i", image_path,
            "-i", audio_file,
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

        logger.info(f"Rendering comic panel segment {seg.id}/{total_segs} with Ken Burns effect")
        run_ffmpeg(args)

        if on_progress:
            on_progress(((idx + 1) / total_segs) * 80.0)

    list_file_path = "samples/audio/comic_concat_list.txt"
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

    logger.info(f"Concatenating {len(temp_segment_files)} comic segments into {output_path}")
    run_ffmpeg(concat_args)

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
    logger.info(f"Comic render complete: {output_path}")
