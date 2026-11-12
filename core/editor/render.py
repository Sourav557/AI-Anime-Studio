"""Render the native Assemble timeline through FFmpeg."""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Callable, Optional

from core.editor.model import Timeline
from core.ffmpeg_utils import FFmpegError, probe, run_ffmpeg
from core.project import Project
from core.render.long_video import render_long_video

_W, _H = 1080, 1920


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def _write_captions(clips, path: str, width: int, height: int) -> None:
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}",
        f"PlayResY: {height}", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Arial,54,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H64000000,0,0,0,0,100,100,0,0,1,3,0,2,40,40,70,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    for clip in clips:
        text = (clip.text or "").replace("\n", r"\N").replace("{", r"\{").replace("}", r"\}")
        lines.append(
            f"Dialogue: 0,{_ass_time(clip.start)},{_ass_time(clip.end)},"
            f"Default,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def render_timeline(timeline: Timeline, output_path: str,
                    settings: dict,
                    on_progress: Optional[Callable[[float], None]] = None) -> str:
    """Render track 0, then composite overlays and burn captions."""
    base_clips = [c for c in timeline.clips
                  if c.role not in ("audio", "caption") and c.track == 0]
    if not base_clips:
        raise ValueError("Timeline has no video clips on the Video track.")

    width = int(settings.get("width", _W))
    height = int(settings.get("height", _H))
    fps = int(settings.get("fps", 30) or 30)
    tmpdir = tempfile.mkdtemp(prefix="assemble_render_")
    try:
        base_project = Project(
            name="assemble render",
            settings=dict(settings),
            segments=timeline.to_segments())
        base_path = os.path.join(tmpdir, "base.mp4")
        render_long_video(
            base_project, base_path,
            on_progress=(lambda value: on_progress(value * 0.7)) if on_progress else None)

        overlays = [c for c in timeline.clips
                    if c.role == "video" and c.track == 1]
        captions = [c for c in timeline.clips if c.role == "caption"]
        if not overlays and not captions:
            shutil.copyfile(base_path, output_path)
            if on_progress:
                on_progress(100.0)
            return output_path

        inputs = ["-i", base_path]
        filters = ["[0:v]setpts=PTS-STARTPTS[v0]"]
        current = "v0"
        for index, clip in enumerate(overlays, 1):
            if not clip.source_path or not os.path.exists(clip.source_path):
                raise FileNotFoundError(
                    f"Overlay media not found: {clip.source_path}")
            if clip.media_type == "image":
                inputs += ["-loop", "1", "-t", f"{clip.duration:.3f}",
                           "-i", clip.source_path]
            else:
                inputs += ["-ss", f"{clip.in_point:.3f}", "-t",
                           f"{clip.duration:.3f}", "-i", clip.source_path]
            label = f"ov{index}"
            filters.append(
                f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
                f"setpts=PTS-STARTPTS+{clip.start:.3f}/TB[{label}]")
            next_label = f"v{index}"
            filters.append(
                f"[{current}][{label}]overlay=0:0:"
                f"enable='between(t,{clip.start:.3f},{clip.end:.3f})'[{next_label}]")
            current = next_label

        caption_path = os.path.join(tmpdir, "captions.ass")
        if captions:
            _write_captions(captions, caption_path, width, height)
            escaped = caption_path.replace("\\", "/").replace(":", r"\:")
            filters.append(f"[{current}]ass='{escaped}'[vout]")
            current = "vout"

        args = inputs + [
            "-filter_complex", ";".join(filters), "-map", f"[{current}]",
            "-map", "0:a?", "-c:v", "libx264", "-preset", "medium",
            "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-y", output_path,
        ]
        run_ffmpeg(args)
        if on_progress:
            on_progress(100.0)
        return output_path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
