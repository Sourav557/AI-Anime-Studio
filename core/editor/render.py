"""Render the native Assemble timeline through FFmpeg."""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Callable, Optional

from core.editor.model import Timeline
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project, Audio
from core.render.long_video import render_long_video

_W, _H = 1080, 1920


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def _ass_color(value: str) -> str:
    value = (value or "#FFFFFF").lstrip("#")
    if len(value) != 6:
        value = "FFFFFF"
    red, green, blue = value[0:2], value[2:4], value[4:6]
    return f"&H00{blue}{green}{red}"


def _write_captions(clips, path: str, width: int, height: int,
                    style: dict | None = None) -> None:
    style = style or {}
    font_size = max(16, int(style.get("font_size", 54)))
    position = style.get("position", "bottom")
    alignment = {"bottom": 2, "center": 5, "top": 8}.get(position, 2)
    margin_v = 70 if position != "center" else 0
    color = _ass_color(style.get("color", "#FFFFFF"))
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}",
        f"PlayResY: {height}", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,Arial,{font_size},{color},&H000000FF,&H00000000,"
        f"&H64000000,0,0,0,0,100,100,0,0,1,3,0,{alignment},40,40,{margin_v},1",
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
    """Render video, independent audio, overlays and captions."""
    base_clips = [c for c in timeline.clips
                  if c.role not in ("audio", "caption") and c.track == 0]
    if not base_clips:
        raise ValueError("Timeline has no video clips on the Video track.")

    width = int(settings.get("width", _W))
    height = int(settings.get("height", _H))
    tmpdir = tempfile.mkdtemp(prefix="assemble_render_")
    try:
        base_project = Project(
            name="assemble render", settings=dict(settings),
            segments=timeline.to_segments())
        for segment in base_project.segments:
            # Timeline audio is mixed separately from the Audio track.
            segment.audio = Audio(file=None, duration=None)
        base_path = os.path.join(tmpdir, "base.mp4")
        render_long_video(
            base_project, base_path,
            on_progress=(lambda value: on_progress(value * 0.7)) if on_progress else None)

        overlays = [c for c in timeline.clips
                    if c.role == "video" and c.track == 1]
        captions = [c for c in timeline.clips if c.role == "caption"]
        audio_clips = [c for c in timeline.clips if c.role == "audio"]
        if not overlays and not captions and not audio_clips:
            shutil.copyfile(base_path, output_path)
            if on_progress:
                on_progress(100.0)
            return output_path

        inputs = ["-i", base_path]
        filters = ["[0:v]setpts=PTS-STARTPTS[v0]"]
        current = "v0"
        next_input = 1

        audio_labels = []
        for index, clip in enumerate(audio_clips, 1):
            if not clip.source_path or not os.path.exists(clip.source_path):
                raise FileNotFoundError(
                    f"Audio media not found: {clip.source_path}")
            inputs += ["-i", clip.source_path]
            delay = int(max(0.0, clip.start) * 1000)
            label = f"a{index}"
            filters.append(
                f"[{next_input}:a]atrim=start={max(0.0, clip.in_point):.3f}:"
                f"end={max(0.0, clip.in_point) + clip.duration:.3f},"
                f"asetpts=PTS-STARTPTS,adelay={delay}|{delay},"
                f"volume={clip.volume:.2f}[{label}]")
            audio_labels.append(label)
            next_input += 1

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
                f"[{next_input}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
                f"setpts=PTS-STARTPTS+{clip.start:.3f}/TB[{label}]")
            next_label = f"v{index}"
            filters.append(
                f"[{current}][{label}]overlay=0:0:"
                f"enable='between(t,{clip.start:.3f},{clip.end:.3f})'[{next_label}]")
            current = next_label
            next_input += 1

        caption_path = os.path.join(tmpdir, "captions.ass")
        if captions:
            _write_captions(captions, caption_path, width, height,
                            settings.get("caption_style"))
            escaped = caption_path.replace("\\", "/").replace(":", r"\:")
            filters.append(f"[{current}]ass='{escaped}'[vout]")
            current = "vout"

        if audio_labels:
            if len(audio_labels) == 1:
                filters.append(f"[{audio_labels[0]}]anull[aout]")
            else:
                filters.append(
                    "".join(f"[{label}]" for label in audio_labels) +
                    f"amix=inputs={len(audio_labels)}:normalize=0[aout]")
            audio_map = ["-map", "[aout]"]
        else:
            audio_map = ["-an"]

        args = inputs + [
            "-filter_complex", ";".join(filters), "-map", f"[{current}]",
            *audio_map, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{timeline.duration:.3f}",
            "-y", output_path,
        ]
        run_ffmpeg(args)
        if on_progress:
            on_progress(100.0)
        return output_path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
