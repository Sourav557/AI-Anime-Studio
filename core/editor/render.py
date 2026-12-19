"""Render the native Assemble timeline through FFmpeg."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

from core.editor.audio_curve import (
    frame_position_expression, opacity_expression, position_expression,
    rotation_expression, scale_expression, volume_expression,
)
from core.editor.inspector import (
    audio_chain_filters, audio_segment_filters, inspector_state,
    segments_valid, source_span,
)
from core.editor.model import Timeline, TimelineClip
from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import Segment
from core.render.long_video import _effect_filters
from core.render.transitions import build_xfade_chain, normalize_transition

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


_ASS_ALIGN = {"bottom": 2, "center": 5, "top": 8, "lower-left": 1,
              "lower-right": 3}


def _ass_escape(text: str) -> str:
    return ((text or "").replace("\n", r"\N")
            .replace("{", r"\{").replace("}", r"\}"))


def _write_captions(clips, path: str, width: int, height: int,
                    style: dict | None = None) -> None:
    """ASS for caption + title clips.

    ``style`` is project settings["caption_style"] — either the legacy
    {font_size, position, color} dict or a library caption preset
    (core.editor.library_presets.caption_style) carrying bold, outline,
    border_style, highlight and animation (karaoke/pop/none). Title
    clips carry effects["title_style"] with position/animation; both
    are export-real through this writer.
    """
    style = style or {}
    font_size = max(16, int(style.get("font_size", 54)))
    position = style.get("position", "bottom")
    alignment = _ASS_ALIGN.get(position, 2)
    margin_v = 70 if position != "center" else 0
    color = _ass_color(style.get("color", "#FFFFFF"))
    highlight = _ass_color(style.get("highlight", "#FFD166"))
    animation = str(style.get("animation", "none") or "none")
    bold = -1 if style.get("bold") else 0
    outline = max(0, int(style.get("outline", 3)))
    border_style = 3 if int(style.get("border_style", 1) or 1) == 3 else 1
    # Karaoke fills Secondary -> Primary, so Primary is the highlight.
    primary, secondary = ((highlight, color) if animation == "karaoke"
                          else (color, highlight))
    # Boxed captions need an opaque back colour; others keep the soft one.
    back = "&H00000000" if border_style == 3 else "&H64000000"
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}",
        f"PlayResY: {height}", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,Arial,{font_size},{primary},{secondary},"
        f"&H00000000,{back},{bold},0,0,0,100,100,0,0,{border_style},"
        f"{outline},0,{alignment},40,40,{margin_v},1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    for clip in clips:
        raw = clip.text or ""
        text = _ass_escape(raw)
        effects = getattr(clip, "effects", {}) or {}
        if effects.get("caption_safe_area"):
            # Safe area = bottom-centre with margin, not top of frame.
            text = r"{\an2}" + text
        title = effects.get("title_style")
        if title:
            size = max(16, int(title.get("font_size", 54)))
            t_position = title.get("position", "bottom")
            t_align = _ASS_ALIGN.get(t_position, 2)
            ass_color = _ass_color(title.get("color", "#FFFFFF"))
            inline = "&H" + ass_color[-6:] + "&"
            t_bold = 1 if title.get("bold", True) else 0
            t_outline = max(0, int(title.get("outline", 3)))
            tags = (f"\\fs{size}\\an{t_align}\\c{inline}"
                    f"\\b{t_bold}\\bord{t_outline}")
            t_anim = str(title.get("animation", "fade") or "fade")
            if t_anim == "fade":
                tags += r"\fad(220,220)"
            elif t_anim == "pop":
                tags += (r"\fscx55\fscy55"
                         r"\t(0,200,\fscx100\fscy100)\fad(60,160)")
            elif t_anim == "slide-up":
                x = 70 if t_position == "lower-left" else width // 2
                y = {"top": 90, "center": height // 2}.get(
                    t_position, height - 110)
                tags += f"\\move({x},{y + 46},{x},{y},0,320)\\fad(80,180)"
            text = "{" + tags + "}" + text
        elif animation == "karaoke" and raw.strip():
            words = raw.split()
            span_cs = max(10, int(round(
                (float(clip.end) - float(clip.start)) * 100)))
            per_word = max(8, span_cs // max(1, len(words)))
            text = " ".join(
                "{\\k%d}%s" % (per_word, _ass_escape(word))
                for word in words)
        elif animation == "pop":
            text = (r"{\fscx60\fscy60\t(0,180,\fscx100\fscy100)}" + text)
        lines.append(
            f"Dialogue: 0,{_ass_time(clip.start)},{_ass_time(clip.end)},"
            f"Default,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def _duck_audio_buses(bus_labels, settings):
    """Return (labels, filters) with music ducked under dialogue."""
    dialogue = (
        list(bus_labels.get("dialogue", []))
        + list(bus_labels.get("effects", [])))
    music = list(bus_labels.get("music", []))
    if not (settings.get("auto_duck", True) and dialogue and music):
        return None, []
    filters = []

    def mix_bus(labels, name):
        if len(labels) == 1:
            filters.append(f"[{labels[0]}]anull[{name}]")
        else:
            filters.append(
                "".join(f"[{item}]" for item in labels) +
                f"amix=inputs={len(labels)}:normalize=0[{name}]")

    mix_bus(dialogue, "a_main")
    mix_bus(music, "a_music")
    filters.append("[a_main]asplit=2[a_main_sc][a_main_out]")
    filters.append(
        "[a_music][a_main_sc]sidechaincompress="
        "threshold=0.04:ratio=6:attack=20:release=500"
        "[a_music_duck]")
    return ["a_main_out", "a_music_duck"], filters


def _wait_for_resume(pause_event=None, cancel_event=None) -> None:
    while pause_event is not None and pause_event.is_set():
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("FFmpeg process cancelled by user.")
        time.sleep(0.1)
    if cancel_event is not None and cancel_event.is_set():
        raise RuntimeError("FFmpeg process cancelled by user.")


def _color_tags(settings: dict):
    primaries = str(settings.get("color_primaries", "bt709") or "bt709")
    transfer = str(settings.get("color_trc", "bt709") or "bt709")
    space = str(settings.get("colorspace", "bt709") or "bt709")
    color_range = str(settings.get("color_range", "tv") or "tv")
    args = ["-color_primaries", primaries, "-color_trc", transfer,
            "-colorspace", space, "-color_range", color_range]
    if settings.get("hdr"):
        args += ["-x265-params",
                 f"colorprim={primaries}:transfer={transfer}:"
                 f"colormatrix={space}:hdr-opt=1:repeat-headers=1"]
    elif str(settings.get("encoder", "libx264")) == "libx264":
        args += ["-x264-params",
                 f"colorprim={primaries}:transfer={transfer}:"
                 f"colormatrix={space}"]
    return args


def _video_encode_base(settings: dict):
    if settings.get("hdr"):
        crf = {"Draft": 30, "High": 20}.get(
            str(settings.get("quality_preset", "Standard")), 25)
        if settings.get("crf") is not None:
            crf = int(settings["crf"])
        return ["-c:v", "libx265", "-preset", "medium",
                "-crf", str(crf), "-pix_fmt", "yuv420p10le"]
    quality = str(settings.get("quality_preset", "Standard"))
    preset = {"Draft": "veryfast", "High": "slow"}.get(quality, "medium")
    crf = {"Draft": 28, "High": 16}.get(quality, 20)
    if settings.get("crf") is not None:
        crf = int(settings["crf"])
    encoder = str(settings.get("encoder", "libx264"))
    bitrate = str(settings.get("video_bitrate", "") or "").strip()
    if encoder == "h264_nvenc":
        args = ["-c:v", "h264_nvenc", "-preset", "p5",
                "-pix_fmt", "yuv420p"]
        args += (["-b:v", bitrate] if bitrate else ["-cq", str(crf)])
        return args
    if encoder == "h264_qsv":
        args = ["-c:v", "h264_qsv", "-pix_fmt", "nv12"]
        args += (["-b:v", bitrate] if bitrate
                 else ["-global_quality", str(crf)])
        return args
    if encoder == "h264_amf":
        args = ["-c:v", "h264_amf", "-quality", "balanced",
                "-pix_fmt", "yuv420p"]
        if bitrate:
            args += ["-rc", "vbr", "-b:v", bitrate]
        else:
            args += ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf)]
        return args
    # Preferences > Performance render threads: 0 = encoder auto
    # (with the historical 2-thread cap at 4K to bound memory);
    # an explicit user value wins at every size.
    threads = max(0, int(settings.get("render_threads") or 0))
    if int(settings.get("width", 0)) >= 3840:
        args = ["-c:v", "libx264", "-preset", "ultrafast"]
        args += (["-b:v", bitrate, "-maxrate", bitrate,
                  "-bufsize", bitrate] if bitrate
                 else ["-crf", str(max(34, crf))])
        return args + ["-pix_fmt", "yuv420p",
                       "-threads", str(threads or 2)]
    args = ["-c:v", "libx264", "-preset", preset]
    args += (["-b:v", bitrate, "-maxrate", bitrate,
              "-bufsize", bitrate] if bitrate
             else ["-crf", str(crf)])
    args += ["-pix_fmt", "yuv420p"]
    if threads:
        args += ["-threads", str(threads)]
    return args


def _video_encode(settings: dict):
    return _video_encode_base(settings) + _color_tags(settings)


def _audio_encode(settings: dict):
    codec = str(settings.get("audio_codec", "aac") or "aac")
    bitrate = str(settings.get("audio_bitrate", "192k") or "192k")
    sample_rate = int(settings.get("audio_sample_rate", 48000) or 48000)
    channels = int(settings.get("audio_channels", 2) or 2)
    return ["-c:a", codec, "-b:a", bitrate, "-ar", str(sample_rate),
            "-ac", str(channels)]


def _clip_signature(clip, settings: dict) -> str:
    payload = {
        "clip": clip.to_dict(),
        "width": settings.get("width"),
        "height": settings.get("height"),
        "fps": settings.get("fps"),
        "quality": settings.get("quality_preset"),
        "crf": settings.get("crf"),
        "video_bitrate": settings.get("video_bitrate"),
        "audio_bitrate": settings.get("audio_bitrate"),
        "audio_codec": settings.get("audio_codec", "aac"),
        "audio_sample_rate": settings.get("audio_sample_rate", 48000),
        "audio_channels": settings.get("audio_channels", 2),
        "color_primaries": settings.get("color_primaries", "bt709"),
        "color_trc": settings.get("color_trc", "bt709"),
        "colorspace": settings.get("colorspace", "bt709"),
        "color_range": settings.get("color_range", "tv"),
        "hdr": settings.get("hdr", False),
        "pix_fmt": settings.get("pix_fmt", "yuv420p"),
        "encoder": settings.get("encoder", "libx264"),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _manifest_path(directory: str) -> str:
    return os.path.join(directory, "render_manifest.json")


def _read_manifest(directory: str) -> dict:
    path = _manifest_path(directory)
    if not os.path.exists(path):
        return {"clips": {}}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data.get("clips"), dict):
            data["clips"] = {}
        return data
    except (OSError, ValueError):
        return {"clips": {}}


def _write_manifest(directory: str, manifest: dict) -> None:
    path = _manifest_path(directory)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
    os.replace(temp, path)


def _static_transform(clip, width: int, height: int) -> str:
    """Build a static crop/pad/rotate transform for a base clip."""
    if not inspector_state(clip)["transform_enabled"]:
        return ""
    parts = []
    scale = max(0.5, min(2.5, float(getattr(clip, "scale", 1.0) or 1.0)))
    rotation = float(getattr(clip, "rotation", 0.0) or 0.0)
    x = float(getattr(clip, "position_x", 0.0) or 0.0)
    y = float(getattr(clip, "position_y", 0.0) or 0.0)
    if abs(scale - 1.0) > 0.001:
        parts.append(
            f"scale=trunc(iw*{scale:.4f}/2)*2:"
            f"trunc(ih*{scale:.4f}/2)*2")
    if abs(rotation) > 0.001:
        parts.append(
            f"rotate={rotation:.3f}*PI/180:ow={width}:oh={height}:"
            "c=black@0")
    if abs(x) > 0.001 or abs(y) > 0.001 or scale >= 1.0:
        if scale >= 1.0:
            parts.append(
                f"crop={width}:{height}:(iw-{width})/2-{x:.2f}:"
                f"(ih-{height})/2-{y:.2f}")
        else:
            parts.append(
                f"pad={width}:{height}:(ow-iw)/2+{x:.2f}:"
                f"(oh-ih)/2+{y:.2f}:color=black")
    return ("," + ",".join(parts)) if parts else ""


def _crop_prefix(clip) -> str:
    box = (getattr(clip, "effects", {}) or {}).get("crop_box")
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return ""
    x, y, w, h = (max(0.0, min(1.0, float(value))) for value in box)
    w = max(0.05, min(w, 1.0 - x))
    h = max(0.05, min(h, 1.0 - y))
    return (
        f"crop=trunc(iw*{w:.4f}/2)*2:trunc(ih*{h:.4f}/2)*2:"
        f"trunc(iw*{x:.4f}/2)*2:trunc(ih*{y:.4f}/2)*2,")


def flatten_sequences(timeline: Timeline, sequence_map, depth=0) -> Timeline:
    """Expand nested sequence clips into ordinary timeline clips."""
    if not sequence_map or depth > 4:
        return timeline
    output = Timeline(name=timeline.name)
    output.muted_tracks = set(timeline.muted_tracks)
    output.hidden_tracks = set(timeline.hidden_tracks)
    output.locked_tracks = set(timeline.locked_tracks)
    output.markers = copy.deepcopy(timeline.markers)
    for clip in timeline.clips:
        if clip.media_type != "sequence" or not clip.sequence_id:
            output.clips.append(copy.deepcopy(clip))
            continue
        child_data = sequence_map.get(clip.sequence_id)
        if isinstance(child_data, dict):
            child = Timeline.from_dict(child_data)
        elif isinstance(child_data, Timeline):
            child = child_data
        else:
            continue
        child = flatten_sequences(child, sequence_map, depth + 1)
        visible_start = clip.in_point
        visible_end = clip.in_point + clip.duration
        for nested in child.clips:
            start = max(nested.start, visible_start)
            end = min(nested.end, visible_end)
            if end <= start:
                continue
            clone = TimelineClip.from_dict(nested.to_dict())
            clone.start = clip.start + (start - visible_start)
            clone.duration = end - start
            clone.in_point = nested.in_point + (start - nested.start)
            clone.track = nested.track
            output.clips.append(clone)
    return output


def _measure_loudness(timeline: Timeline, duration: float,
                      directory: str):
    """Run loudnorm measurement on the mixed preview audio."""
    try:
        from core.editor.preview import render_preview_audio
        fd, wav = tempfile.mkstemp(dir=directory, suffix=".wav")
        os.close(fd)
        try:
            render_preview_audio(timeline, 0.0, duration, wav)
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                return None
            process = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", wav,
                 "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                 "-f", "null", "-"],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                check=False)
            text = process.stderr.decode("utf-8", "replace")
            start = text.rfind("{")
            end = text.rfind("}")
            if start < 0 or end <= start:
                return None
            stats = json.loads(text[start:end + 1])
            if stats.get("input_i") in (None, "-inf", "inf"):
                return None
            return stats
        finally:
            try:
                os.remove(wav)
            except OSError:
                pass
    except Exception:
        return None


def _active_angle(clip):
    angles = list(getattr(clip, "angles", []) or [])
    if angles:
        index = max(0, min(len(angles) - 1,
                           int(getattr(clip, "angle_index", 0) or 0)))
        path = angles[index]
        offsets = list(getattr(clip, "angle_offsets", []) or [])
        offset = float(offsets[index]) if index < len(offsets) else 0.0
        if path and os.path.exists(path):
            return path, offset
    return clip.source_path, 0.0


def _active_source(clip) -> str:
    """Resolve the selected camera angle, falling back to the clip source."""
    return _active_angle(clip)[0]


def _base_opacity_filter(clip, settings: dict) -> str:
    """Opacity for base-track clips: RGB scaled toward black.

    Keyframed opacity interpolates linearly via a geq expression in
    ``T`` (clip-local seconds); static opacity multiplies in. The
    compositing section toggle bypasses both. Overlay clips use real
    alpha instead (see render_timeline).
    """
    state = inspector_state(clip)
    if not state["compositing_enabled"]:
        return ""
    levels = []
    animation_off = (state["animation_preset"] != "none"
                     and not state["animation_enabled"])
    if clip.opacity_keyframes and not animation_off:
        levels.append(opacity_expression(
            clip.opacity_keyframes, clip.duration, 1.0))
    if abs(float(clip.opacity) - 1.0) > 0.001:
        levels.append(f"{max(0.0, min(1.0, clip.opacity)):.3f}")
    if not levels:
        return ""
    level = "*".join(f"({item})" for item in levels)
    return (f",format=rgba,geq=r='r(X,Y)*{level}':g='g(X,Y)*{level}'"
            f":b='b(X,Y)*{level}',format={settings.get('pix_fmt', 'yuv420p')}")


def _render_ramped_clip(clip, index: int, settings: dict,
                        directory: str, cancel_event=None) -> str:
    """Speed-ramp render: trim+setpts per segment, then concat.

    Each segment renders through the ordinary normalized path (color,
    transform, fit all honored); fades/opacity/animation keyframes
    apply once after concat, not per segment.
    """
    width = int(settings.get("width", _W))
    height = int(settings.get("height", _H))
    span = source_span(clip)
    parts = []
    for seg_index, segment in enumerate(clip.speed_segments):
        sub = copy.deepcopy(clip)
        seg_span = (float(segment["end"]) - float(segment["start"])) * span
        sub.in_point = clip.in_point + float(segment["start"]) * span
        sub.speed = float(segment["speed"])
        sub.speed_segments = []
        sub.source_duration = seg_span
        sub.duration = max(0.05, seg_span / sub.speed)
        sub.effects = {k: v for k, v in clip.effects.items()
                       if k not in ("fade_in", "fade_out")}
        sub.opacity_keyframes = []
        sub.scale_keyframes = []
        sub.position_keyframes = []
        sub.rotation_keyframes = []
        sub.inspector = dict(clip.inspector)
        sub.inspector["animation_preset"] = "none"
        parts.append(_render_normalized_clip(
            sub, index, settings, directory, cancel_event=cancel_event,
            _output_name=f"clip_{index}_seg{seg_index}.mp4"))
    output = os.path.join(directory, f"clip_{index}.mp4")
    inputs = []
    for path in parts:
        inputs += ["-i", path]
    fade_effects = _effect_filters(
        Segment(id=index, analysis_data={"effects": {
            k: clip.effects[k] for k in ("fade_in", "fade_out")
            if k in clip.effects}}),
        clip.duration, width, height)
    graph = ("".join(f"[{i}:v]" for i in range(len(parts)))
             + f"concat=n={len(parts)}:v=1:a=0"
             + fade_effects + _base_opacity_filter(clip, settings)
             + "[v]")
    run_ffmpeg(inputs + [
        "-filter_complex", graph, "-map", "[v]", "-an",
        *_video_encode(settings), "-t", f"{clip.duration:.3f}",
        "-y", output], cancel_event=cancel_event)
    info = probe(output)
    if abs(float(info.get("duration", 0.0)) - clip.duration) > 0.5:
        raise RuntimeError(
            f"Ramped clip {index} has wrong duration: "
            f"{info.get('duration')} vs {clip.duration}")
    return output


def _render_normalized_clip(clip, index: int, settings: dict,
                            directory: str, cancel_event=None,
                            _output_name=None) -> str:
    """Render one base clip to a video-only normalized MP4."""
    width = int(settings.get("width", _W))
    height = int(settings.get("height", _H))
    fps = int(settings.get("fps", 30) or 30)
    output = os.path.join(directory, _output_name or f"clip_{index}.mp4")
    if (clip.media_type != "image"
            and segments_valid(getattr(clip, "speed_segments", []) or [])):
        return _render_ramped_clip(
            clip, index, settings, directory, cancel_event=cancel_event)
    effects = _effect_filters(
        Segment(id=index, analysis_data={"effects": clip.effects}),
        clip.duration, width, height)
    speed = max(0.1, min(4.0, float(getattr(clip, "speed", 1.0) or 1.0)))
    source_duration = float(getattr(clip, "source_duration", None)
                            or (clip.duration * speed))
    source_path, angle_offset = _active_angle(clip)
    source_start = max(0.0, clip.in_point + angle_offset)
    if clip.media_type == "image":
        inputs = ["-loop", "1", "-t", f"{clip.duration:.3f}",
                  "-i", source_path]
    else:
        lead = min(2.0, max(0.0, source_start))
        input_start = max(0.0, source_start - lead)
        inputs = ["-ss", f"{input_start:.3f}", "-i", source_path,
                  "-ss", f"{source_start - input_start:.3f}",
                  "-t", f"{source_duration:.3f}"]
    transform = _static_transform(clip, width, height)
    motion = ""
    _state = inspector_state(clip)
    _animation_off = (_state["animation_preset"] != "none"
                      and not _state["animation_enabled"])
    if (clip.scale_keyframes or clip.position_keyframes) \
            and not _animation_off:
        zoom = scale_expression(
            clip.scale_keyframes, clip.duration, fps, 1.0) \
            if clip.scale_keyframes else "1.000"
        x_points = [
            {"time": float(k["time"]), "value": float(k.get("x", 0.0))}
            for k in clip.position_keyframes]
        y_points = [
            {"time": float(k["time"]), "value": float(k.get("y", 0.0))}
            for k in clip.position_keyframes]
        x_expr = frame_position_expression(x_points, clip.duration, fps, 0.0) \
            if x_points else "0"
        y_expr = frame_position_expression(y_points, clip.duration, fps, 0.0) \
            if y_points else "0"
        rotate = ""
        if clip.rotation_keyframes:
            angle = rotation_expression(
                clip.rotation_keyframes, clip.duration, clip.rotation)
            rotate = (
                f",rotate='({angle})*PI/180:ow=iw:oh=ih:c=black@0'")
        # loop=size=1 freezes a video clip on its first frame; it is
        # only correct for still images (Ken Burns). Video clips must
        # keep flowing through zoompan frame by frame.
        _loop = (",tpad=stop_mode=clone:stop_duration=2,"
                 "loop=loop=-1:size=1:start=0"
                 if clip.media_type == "image" else "")
        motion = (
            f",zoompan=z='{zoom}':x='(iw-iw/zoom)/2+({x_expr})':"
            f"y='(ih-ih/zoom)/2+({y_expr})':"
            f"d=1:s={width}x{height}:fps={fps}{rotate}"
            f"{_loop},setpts=PTS-STARTPTS")
    speed_filter = (f",setpts=PTS/{speed:.4f}" if speed != 1.0 else "")
    fill = str(settings.get("frame_fill", "blur") or "blur")
    crop_prefix = _crop_prefix(clip)
    fit_mode = str(_state["fit_mode"] or "fit")
    if fit_mode == "fill":
        framing = (f"scale={width}:{height}"
                   ":force_original_aspect_ratio=increase,"
                   f"crop={width}:{height},setsar=1,")
    elif fit_mode == "stretch":
        framing = f"scale={width}:{height},setsar=1,"
    else:
        framing = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"format=rgba,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:"
            "color=black@0,setsar=1,")
    foreground = (
        f"{crop_prefix}{framing}"
        f"fps={fps}{speed_filter}{transform}")
    # Library "Blurred Background" effect forces the blur fill (and a
    # stronger, darker blur) even when the project fill is black bars.
    blurred_bg = bool((getattr(clip, "effects", {}) or {}).get(
        "blurred_background"))
    if fit_mode == "fit" and (fill == "blur" or blurred_bg):
        sigma = 44 if blurred_bg else 28
        darken = ",eq=brightness=-0.08:saturation=1.1" if blurred_bg else ""
        background = (
            f"{crop_prefix}"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},gblur=sigma={sigma}{darken}")
        graph = (
            f"[0:v]{foreground}[fg];"
            f"[0:v]{background}[bg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2:eof_action=repeat,"
            f"setsar=1{motion},tpad=stop_mode=clone:stop_duration=5,"
            f"format={settings.get('pix_fmt', 'yuv420p')}{effects}"
            f"{_base_opacity_filter(clip, settings)}[v]")
        args = inputs + [
            "-filter_complex", graph, "-map", "[v]", "-an",
            *_video_encode(settings), "-t", f"{clip.duration:.3f}",
            "-y", output]
    else:
        video_filter = (
            f"{foreground}{motion},tpad=stop_mode=clone:stop_duration=5,"
            f"format={settings.get('pix_fmt', 'yuv420p')}{effects}"
            f"{_base_opacity_filter(clip, settings)}")
        args = inputs + [
            "-vf", video_filter, "-an", *_video_encode(settings),
            "-t", f"{clip.duration:.3f}", "-y", output]
    run_ffmpeg(args, cancel_event=cancel_event)
    if not os.path.exists(output) or os.path.getsize(output) < 1024:
        raise RuntimeError(
            f"Normalized clip {index} is empty: {output}")
    info = probe(output)
    if abs(float(info.get("duration", 0.0)) - clip.duration) > 0.5:
        raise RuntimeError(
            f"Normalized clip {index} has wrong duration: "
            f"{info.get('duration')} vs {clip.duration}")
    if (int(info.get("width", 0)) != width
            or int(info.get("height", 0)) != height):
        raise RuntimeError(
            f"Normalized clip {index} has wrong size: "
            f"{info.get('width')}x{info.get('height')} vs "
            f"{width}x{height}")
    return output


def _transition_plan(base_clips, crossfade: float):
    """Per-boundary transition plan using canonical transition names.

    Styles resolve through core.render.transitions.normalize_transition
    (aliases like "crossfade"/"punch" become "dissolve"/"zoomin",
    unknown styles fall back to "dissolve", "cut" forces duration 0).
    The legacy default style token "fade" is preserved verbatim in the
    plan for backward compatibility; the chain builder resolves it to
    the same xfade=fade dissolve it always rendered.
    """
    plan = []
    for index in range(1, len(base_clips)):
        clip = base_clips[index]
        requested = crossfade if clip.transition is None else clip.transition
        duration_before = base_clips[index - 1].duration
        duration_after = clip.duration
        raw_style = str(clip.transition_style or "fade")
        style = normalize_transition(raw_style)
        if raw_style.strip().lower() == "fade":
            style = "fade"
        duration = max(0.0, min(requested, duration_before * 0.45,
                                duration_after * 0.45))
        if style == "cut":
            duration = 0.0
        plan.append({"duration": duration, "style": style})
    return plan


def _map_time(seconds: float, base_clips, plan) -> float:
    shift = 0.0
    for index, transition in enumerate(plan, 1):
        if seconds >= base_clips[index].start:
            shift += transition["duration"]
    return max(0.0, seconds - shift)


def _render_base_track(base_clips, settings: dict, directory: str,
                       plan=None, on_progress=None, cancel_event=None,
                       pause_event=None) -> str:
    """Render a base track, optionally with global crossfade transitions."""
    normalized = []
    manifest = _read_manifest(directory)
    prepared = {}

    def prepare(index, clip):
        active_source = _active_source(clip)
        if not active_source or not os.path.exists(active_source):
            raise FileNotFoundError(f"Clip media not found: {active_source}")
        signature = _clip_signature(clip, settings)
        entry = manifest["clips"].get(str(index)) or {}
        cached = os.path.join(directory, f"clip_{index}.mp4")
        if (entry.get("signature") == signature
                and os.path.exists(cached)
                and os.path.getsize(cached) > 0):
            return index, cached, signature, True
        path = _render_normalized_clip(
            clip, index, settings, directory, cancel_event=cancel_event)
        return index, path, signature, False

    workers = min(4, max(1, (os.cpu_count() or 2) // 2),
                  len(base_clips))
    if int(settings.get("width", 0)) >= 3840:
        workers = 1
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(prepare, index, clip): index
                for index, clip in enumerate(base_clips)}
            for done, future in enumerate(as_completed(futures), 1):
                index, path, signature, was_cached = future.result()
                prepared[index] = path
                if not was_cached:
                    manifest["clips"][str(index)] = {
                        "signature": signature,
                        "path": os.path.basename(path),
                        "status": "complete",
                    }
                    _write_manifest(directory, manifest)
                if on_progress:
                    on_progress(
                        (done / max(1, len(base_clips))) * 45.0)
                _wait_for_resume(pause_event, cancel_event)
    else:
        for index, clip in enumerate(base_clips):
            index, path, signature, was_cached = prepare(index, clip)
            prepared[index] = path
            if not was_cached:
                manifest["clips"][str(index)] = {
                    "signature": signature,
                    "path": os.path.basename(path),
                    "status": "complete",
                }
                _write_manifest(directory, manifest)
            if on_progress:
                on_progress(((index + 1)
                             / max(1, len(base_clips))) * 45.0)
            _wait_for_resume(pause_event, cancel_event)
    normalized = [prepared[index] for index in range(len(base_clips))]

    if len(normalized) == 1:
        return normalized[0]

    crossfade = max(0.0, float(settings.get("crossfade", 0.0) or 0.0))
    output = os.path.join(directory, "base.mp4")
    inputs = []
    for path in normalized:
        inputs += ["-i", path]
    plan = plan if plan is not None else _transition_plan(
        base_clips, crossfade)
    # Tolerate short/overlong caller plans: missing boundaries are cuts.
    plan = (list(plan) + [{"duration": 0.0, "style": "cut"}]
            * len(normalized))[:len(normalized) - 1]
    if len(normalized) > 100:
        # FFmpeg's filter graph becomes unreliable with hundreds of chained
        # xfades. Preserve the story and use hard cuts (concat-copy below)
        # instead of refusing the preview/export.
        plan = [{"duration": 0.0, "style": "cut"} for _ in plan]
    if not any(entry["duration"] > 0.01 for entry in plan):
        if len(normalized) > 100:
            list_path = os.path.join(directory, "concat.txt")
            with open(list_path, "w", encoding="utf-8") as handle:
                for path in normalized:
                    safe = os.path.abspath(path).replace("\\", "/")
                    safe = safe.replace("'", "'\\''")
                    handle.write(f"file '{safe}'\n")
            run_ffmpeg([
                "-f", "concat", "-safe", "0", "-i", list_path,
                "-c", "copy", "-y", output], cancel_event=cancel_event)
            return output
        filters = "".join(
            f"[{index}:v]" for index in range(len(normalized))) + \
            f"concat=n={len(normalized)}:v=1:a=0[v]"
        args = inputs + [
            "-filter_complex", filters, "-map", "[v]", "-an",
            *_video_encode(settings), "-y", output]
        run_ffmpeg(args, cancel_event=cancel_event)
        return output

    # Shared transition engine: normalises styles (fade/crossfade ->
    # dissolve -> xfade=fade, whip -> smoothleft, ...), clamps each
    # duration to 45% of the adjacent clips, and chains xfade/concat
    # with overlap-corrected offsets.
    durations = [c.duration for c in base_clips]
    filter_graph, total, out_label = build_xfade_chain(
        durations, plan, out_label="vout")
    args = inputs + [
        "-filter_complex", filter_graph, "-map", f"[{out_label}]",
        "-an", *_video_encode(settings), "-t", f"{total:.3f}", "-y", output]
    run_ffmpeg(args, cancel_event=cancel_event)
    return output


def _render_audio_segments(audio_clips, duration: float, directory: str,
                           cancel_event=None) -> str:
    """Mix long audio tracks in time segments to bound FFmpeg input count."""
    from core.editor.preview import render_preview_audio

    segment = 300.0
    paths = []
    start = 0.0
    while start < duration:
        end = min(duration, start + segment)
        path = os.path.join(directory, f"audio_{int(start):06d}.wav")
        overlaps = any(
            clip.end > start and clip.start < end for clip in audio_clips)
        if overlaps:
            temp = Timeline(name="audio segment")
            temp.clips = list(audio_clips)
            render_preview_audio(temp, start, end, path)
        else:
            run_ffmpeg([
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                "-t", f"{end - start:.3f}", "-c:a", "pcm_s16le",
                "-y", path])
        paths.append(path)
        start = end
    if len(paths) == 1:
        return paths[0]
    inputs = []
    for path in paths:
        inputs += ["-i", path]
    labels = "".join(f"[{index}:a]" for index in range(len(paths)))
    output = os.path.join(directory, "audio_track.wav")
    run_ffmpeg(inputs + [
        "-filter_complex", f"{labels}concat=n={len(paths)}:v=0:a=1[a]",
        "-map", "[a]", "-c:a", "pcm_s16le", "-y", output],
        cancel_event=cancel_event)
    return output


def _compose_segment(base_path: str, audio_path: Optional[str],
                     overlays, captions, start: float, end: float,
                     settings: dict, directory: str, index: int,
                     cancel_event=None) -> str:
    length = end - start
    outputs = os.path.join(directory, f"compose_{index:06d}.mp4")
    inputs = ["-ss", f"{start:.3f}", "-t", f"{length:.3f}",
              "-i", base_path]
    if audio_path:
        inputs += ["-ss", f"{start:.3f}", "-t", f"{length:.3f}",
                   "-i", audio_path]
    filters = ["[0:v]setpts=PTS-STARTPTS[v0]"]
    current = "v0"
    next_input = 2 if audio_path else 1
    for clip in overlays:
        if clip.end <= start or clip.start >= end:
            continue
        visible_start = max(start, clip.start)
        visible_end = min(end, clip.end)
        if visible_end - visible_start <= 0.01:
            continue
        if clip.media_type == "image":
            inputs += ["-loop", "1", "-t",
                       f"{visible_end - visible_start:.3f}",
                       "-i", clip.source_path]
        else:
            speed = max(0.25, min(4.0, float(clip.speed)))
            source_start = (
                clip.in_point + (visible_start - clip.start) * speed)
            inputs += ["-ss", f"{source_start:.3f}", "-t",
                       f"{visible_end - visible_start:.3f}",
                       "-i", clip.source_path]
        offset = visible_start - start
        width = int(settings.get("width", _W))
        height = int(settings.get("height", _H))
        opacity = max(0.0, min(1.0, float(clip.opacity)))
        filters.append(
            f"[{next_input}:v]scale={width}:{height}:"
            "force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
            f"format=rgba,colorchannelmixer=aa={opacity:.3f},"
            f"setpts=PTS-STARTPTS+{offset:.3f}/TB[o{next_input}]")
        target = f"v{next_input}"
        filters.append(
            f"[{current}][o{next_input}]overlay="
            f"enable='between(t,{offset:.3f},"
            f"{visible_end - start:.3f})'[{target}]")
        current = target
        next_input += 1
    if captions:
        shifted = []
        for caption in captions:
            if caption.end <= start or caption.start >= end:
                continue
            clone = copy.deepcopy(caption)
            new_start = max(0.0, caption.start - start)
            new_end = min(length, caption.end - start)
            clone.start = new_start
            clone.duration = max(0.0, new_end - new_start)
            if clone.duration > 0.01:
                shifted.append(clone)
        if shifted:
            caption_path = os.path.join(
                directory, f"captions_{index:06d}.ass")
            _write_captions(
                shifted, caption_path,
                int(settings.get("width", _W)),
                int(settings.get("height", _H)),
                settings.get("caption_style"))
            escaped = caption_path.replace("\\", "/").replace(":", r"\:")
            filters.append(f"[{current}]ass='{escaped}'[vcap]")
            current = "vcap"
    args = inputs + ["-filter_complex", ";".join(filters),
                     "-map", f"[{current}]"]
    if audio_path:
        args += ["-map", "1:a:0", *_audio_encode(settings)]
    else:
        args += ["-an"]
    args += [*_video_encode(settings), "-t", f"{length:.3f}",
             "-y", outputs]
    run_ffmpeg(args, cancel_event=cancel_event)
    return outputs


def _segmented_composite(base_path: str, audio_path: Optional[str],
                         overlays, captions, output_path: str,
                         duration: float, settings: dict,
                         directory: str, cancel_event=None) -> str:
    windows = []
    start = 0.0
    while start < duration:
        windows.append((start, min(duration, start + 300.0)))
        start += 300.0

    def render_one(item):
        index, (seg_start, seg_end) = item
        return _compose_segment(
            base_path, audio_path, overlays, captions,
            seg_start, seg_end, settings, directory, index,
            cancel_event=cancel_event)

    workers = min(4, max(1, os.cpu_count() or 1), len(windows))
    if int(settings.get("width", 0)) >= 3840:
        workers = 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        segments = list(pool.map(render_one, enumerate(windows)))
    if len(segments) == 1:
        shutil.copyfile(segments[0], output_path)
        return output_path
    list_path = os.path.join(directory, "compose.txt")
    with open(list_path, "w", encoding="utf-8") as handle:
        for path in segments:
            safe = os.path.abspath(path).replace("\\", "/")
            handle.write(f"file '{safe}'\n")
    run_ffmpeg([
        "-f", "concat", "-safe", "0", "-i", list_path,
        "-c", "copy", "-y", output_path], cancel_event=cancel_event)
    return output_path


_ACTIVE_OUTPUTS: set[str] = set()
_OUTPUT_LOCK = threading.Lock()


def _claim_output(output_path: str) -> str:
    key = os.path.abspath(output_path)
    with _OUTPUT_LOCK:
        if key in _ACTIVE_OUTPUTS:
            raise RuntimeError(
                f"An export is already writing to {key}")
        _ACTIVE_OUTPUTS.add(key)
    return key


def _release_output(key: str) -> None:
    with _OUTPUT_LOCK:
        _ACTIVE_OUTPUTS.discard(key)


def _exclusive_output(func):
    def wrapper(timeline, output_path, *args, **kwargs):
        key = _claim_output(output_path)
        try:
            return func(timeline, output_path, *args, **kwargs)
        finally:
            _release_output(key)
    return wrapper


@_exclusive_output
def render_timeline(timeline: Timeline, output_path: str,
                    settings: dict,
                    on_progress: Optional[Callable[[float], None]] = None,
                    work_dir: Optional[str] = None,
                    cancel_event=None,
                    pause_event=None,
                    sequence_map=None) -> str:
    """Render video, independent audio, overlays and captions.

    When work_dir is supplied, normalized clips and a checkpoint manifest are
    retained so a failed or interrupted export can reuse completed segments.
    """
    if sequence_map:
        timeline = flatten_sequences(timeline, sequence_map)
    base_clips = [c for c in timeline.clips
                  if c.role not in ("audio", "caption", "adjustment")
                  and c.track == 0
                  and 0 not in timeline.hidden_tracks]
    if not base_clips:
        raise ValueError("Timeline has no video clips on the Video track.")

    width = int(settings.get("width", _W))
    height = int(settings.get("height", _H))
    fps = int(settings.get("fps", 30) or 30)
    owns_dir = work_dir is None
    tmpdir = work_dir or tempfile.mkdtemp(prefix="assemble_render_")
    os.makedirs(tmpdir, exist_ok=True)
    try:
        _wait_for_resume(pause_event, cancel_event)
        crossfade = max(0.0, float(settings.get("crossfade", 0.0) or 0.0))
        plan = _transition_plan(base_clips, crossfade)
        base_path = _render_base_track(
            base_clips, settings, tmpdir, plan=plan,
            on_progress=(lambda value: on_progress(value * 0.7))
            if on_progress else None,
            cancel_event=cancel_event,
            pause_event=pause_event)
        _wait_for_resume(pause_event, cancel_event)
        base_duration = float(probe(base_path).get("duration", 0.0) or 0.0)
        if width >= 3840 and base_duration > 300.0:
            for name in os.listdir(tmpdir):
                if name.startswith("clip_") and name.endswith(".mp4"):
                    try:
                        os.remove(os.path.join(tmpdir, name))
                    except OSError:
                        pass

        def mapped(seconds):
            return _map_time(seconds, base_clips, plan)

        overlays = [] if 1 in timeline.hidden_tracks else [
            c for c in timeline.clips
            if c.role == "video" and c.track >= 1
            and c.track not in timeline.hidden_tracks]
        adjustments = [c for c in timeline.clips
                       if c.role == "adjustment"
                       and c.track not in timeline.hidden_tracks]
        captions = [] if (3 in timeline.hidden_tracks
                          or settings.get("caption_mode") == "off") else [
            c for c in timeline.clips if c.role == "caption"]
        audio_clips = [] if 2 in timeline.muted_tracks else [
            c for c in timeline.clips if c.role == "audio"]
        if (not overlays and not captions and not audio_clips
                and not adjustments):
            shutil.copyfile(base_path, output_path)
            if on_progress:
                on_progress(100.0)
            return output_path

        if (not adjustments and crossfade <= 0.01 and (
                (width >= 3840 and base_duration > 300.0)
                or (base_duration > 900.0 and len(overlays) > 10
                    and all(c.media_type == "image" for c in overlays)))):
            audio_track = None
            if audio_clips:
                audio_track = _render_audio_segments(
                    audio_clips, base_duration, tmpdir, cancel_event)
            result = _segmented_composite(
                base_path, audio_track, overlays, captions,
                output_path, base_duration, settings, tmpdir,
                cancel_event)
            if on_progress:
                on_progress(100.0)
            return result

        inputs = ["-i", base_path]
        filters = ["[0:v]setpts=PTS-STARTPTS[v0]"]
        current = "v0"
        next_input = 1

        if len(audio_clips) > 100:
            track = _render_audio_segments(
                audio_clips, base_duration, tmpdir, cancel_event)
            audio_clips = [TimelineClip(
                track, start=0.0, duration=base_duration, track=2,
                media_type="video", role="audio")]

        audio_labels = []
        bus_labels = {"dialogue": [], "music": [], "effects": []}
        for index, clip in enumerate(audio_clips, 1):
            if not clip.source_path or not os.path.exists(clip.source_path):
                raise FileNotFoundError(
                    f"Audio media not found: {clip.source_path}")
            inputs += ["-i", clip.source_path]
            mapped_start = mapped(clip.start)
            mapped_end = mapped(clip.end)
            audio_duration = max(0.05, mapped_end - mapped_start)
            delay = int(mapped_start * 1000)
            label = f"a{index}"
            gain = volume_expression(
                clip.volume_keyframes, audio_duration, clip.volume)
            bus_name = str(getattr(clip, "audio_bus", "dialogue")
                           or "dialogue")
            bus_gain = float(settings.get(f"bus_{bus_name}", 1.0) or 1.0)
            muted = bool(settings.get(f"bus_mute_{bus_name}", False))
            solo_active = any(
                bool(settings.get(f"bus_solo_{name}", False))
                for name in ("dialogue", "music", "effects"))
            if muted or (solo_active and not settings.get(
                    f"bus_solo_{bus_name}", False)):
                bus_gain = 0.0
            if abs(bus_gain - 1.0) > 0.001:
                gain = f"({gain})*{max(0.0, bus_gain):.3f}"
            # Inspector Audio/Speed: fades, pan, denoise, normalize,
            # uniform atempo or segment split/atempo/concat. Chain
            # filters run clip-local (before adelay) so fade times
            # mean what the inspector shows.
            chain = audio_chain_filters(clip, audio_duration)
            chain_text = ("," + ",".join(chain)) if chain else ""
            if segments_valid(getattr(clip, "speed_segments", []) or []):
                filters.extend(audio_segment_filters(
                    clip, f"{next_input}:a", f"{label}_seg",
                    f"a{index}"))
                filters.append(
                    f"[{label}_seg]asetpts=PTS-STARTPTS{chain_text},"
                    f"adelay={delay}|{delay},"
                    f"volume='{gain}':eval=frame[{label}]")
            else:
                # Source span consumed at this speed (duration is the
                # output length); atempo in the chain retimes it back.
                consumed = audio_duration * max(
                    0.1, min(4.0, float(clip.speed or 1.0)))
                filters.append(
                    f"[{next_input}:a]atrim=start="
                    f"{max(0.0, clip.in_point):.3f}:"
                    f"end={max(0.0, clip.in_point) + consumed:.3f},"
                    f"asetpts=PTS-STARTPTS{chain_text},"
                    f"adelay={delay}|{delay},"
                    f"volume='{gain}':eval=frame[{label}]")
            if getattr(clip, "duck", False):
                intervals = [
                    (mapped(other.start), mapped(other.end))
                    for other in audio_clips
                    if other.id != clip.id
                    and mapped(other.start) < mapped_end
                    and mapped(other.end) > mapped_start
                ]
                if intervals:
                    level = max(
                        0.0, min(1.0, float(clip.duck_level or 0.35)))
                    expression = "1"
                    for start, end in intervals:
                        expression = (
                            f"if(between(t,{start:.3f},{end:.3f}),"
                            f"{level:.3f},{expression})")
                    ducked = f"{label}_duck"
                    filters.append(
                        f"[{label}]volume='{expression}':eval=frame"
                        f"[{ducked}]")
                    label = ducked
            audio_labels.append(label)
            bus_labels.setdefault(bus_name, []).append(label)
            next_input += 1

        ducked_labels, duck_filters = _duck_audio_buses(bus_labels, settings)
        if ducked_labels:
            filters.extend(duck_filters)
            audio_labels = ducked_labels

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
            overlay_start = mapped(clip.start)
            overlay_end = mapped(clip.end)
            scale_filter = ""
            if clip.scale_keyframes:
                zoom = scale_expression(
                    clip.scale_keyframes, clip.duration, fps, 1.0)
                scale_filter = (
                    f",zoompan=z='{zoom}':x='(iw-iw/zoom)/2':"
                    f"y='(ih-ih/zoom)/2':d=1:s={width}x{height}:fps={fps}")
            opacity = ""
            levels = []
            _ov_state = inspector_state(clip)
            if clip.opacity_keyframes and _ov_state["compositing_enabled"]:
                levels.append(opacity_expression(
                    clip.opacity_keyframes, clip.duration, 1.0))
            if (abs(float(clip.opacity) - 1.0) > 0.001
                    and _ov_state["compositing_enabled"]):
                levels.append(f"{max(0.0, min(1.0, clip.opacity)):.3f}")
            if levels:
                level = "*".join(f"({item})" for item in levels)
                opacity = (
                    f",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                    f"a='alpha(X,Y)*{level}'")
            transform = _static_transform(clip, width, height)
            clip_effects = _effect_filters(
                Segment(id=0, analysis_data={"effects": clip.effects}),
                clip.duration, width, height)
            if _ov_state["fit_mode"] == "fill":
                _ov_framing = (
                    f"scale={width}:{height}"
                    ":force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},setsar=1")
            elif _ov_state["fit_mode"] == "stretch":
                _ov_framing = f"scale={width}:{height},setsar=1"
            else:
                _ov_framing = (
                    f"scale={width}:{height}"
                    ":force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1")
            filters.append(
                f"[{next_input}:v]{_ov_framing}"
                f"{scale_filter}{transform}{clip_effects}{opacity},"
                f"setpts=PTS-STARTPTS+{overlay_start:.3f}/TB[{label}]")
            next_label = f"v{index}"
            position = "0:0:"
            if clip.position_keyframes:
                x_points = [
                    {"time": overlay_start + float(k["time"]),
                     "value": float(k.get("x", 0.0))}
                    for k in clip.position_keyframes]
                y_points = [
                    {"time": overlay_start + float(k["time"]),
                     "value": float(k.get("y", 0.0))}
                    for k in clip.position_keyframes]
                x_expr = position_expression(
                    x_points, overlay_end, 0.0)
                y_expr = position_expression(
                    y_points, overlay_end, 0.0)
                position = f"x='{x_expr}':y='{y_expr}':"
            blend_mode = str(getattr(clip, "blend_mode", "normal"))
            can_blend = (
                _ov_state["compositing_enabled"]
                and blend_mode in {
                    "screen", "multiply", "add", "overlay", "softlight",
                    "difference", "darken", "lighten",
                }
                and not clip.position_keyframes
                and abs(clip.position_x) < 0.01
                and abs(clip.position_y) < 0.01
            )
            if can_blend:
                filters.append(
                    f"[{current}][{label}]blend=all_mode={blend_mode}:"
                    f"eof_action=pass:"
                    f"enable='between(t,{overlay_start:.3f},"
                    f"{overlay_end:.3f})'[{next_label}]")
            else:
                filters.append(
                    f"[{current}][{label}]overlay={position}"
                    f"enable='between(t,{overlay_start:.3f},{overlay_end:.3f})'"
                    f"[{next_label}]")
            current = next_label
            next_input += 1

        # Adjustment layers (M3): grade the composite (base + overlays)
        # inside each layer's range, before captions are burned in.
        if adjustments:
            from core.editor.shell import adjustment_grade_chain
            for adj_index, clip in enumerate(adjustments, 1):
                chain = adjustment_grade_chain(
                    clip, width, height,
                    mapped(clip.start), mapped(clip.end))
                if not chain:
                    continue
                adj_label = f"adj{adj_index}"
                filters.append(f"[{current}]{chain}[{adj_label}]")
                current = adj_label

        caption_path = os.path.join(tmpdir, "captions.ass")
        if captions:
            mapped_captions = []
            for caption in captions:
                start = mapped(caption.start)
                end = max(start + 0.05, mapped(caption.end))
                mapped_captions.append(type("Caption", (), {
                    "start": start, "end": end, "text": caption.text,
                    "effects": dict(getattr(caption, "effects", {}) or {}),
                })())
            _write_captions(mapped_captions, caption_path, width, height,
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
            audio_label = "aout"
            if settings.get("normalize_loudness"):
                stats = _measure_loudness(timeline, base_duration, tmpdir)
                if stats:
                    filters.append(
                        "[aout]loudnorm=I=-14:TP=-1.5:LRA=11:"
                        f"measured_I={stats['input_i']}:"
                        f"measured_TP={stats['input_tp']}:"
                        f"measured_LRA={stats['input_lra']}:"
                        f"measured_thresh={stats['input_thresh']}:"
                        f"offset={stats.get('target_offset', 0.0)}:"
                        "linear=true[aout_norm]")
                else:
                    filters.append(
                        "[aout]dynaudnorm=p=0.9:m=10:g=15,"
                        "alimiter=limit=0.95[aout_norm]")
                audio_label = "aout_norm"
            # Pad short audio with silence so the muxed streams end together.
            filters.append(f"[{audio_label}]apad[aout_padded]")
            audio_label = "aout_padded"
            audio_map = ["-map", f"[{audio_label}]"]
        else:
            audio_map = ["-an"]

        args = inputs + [
            "-filter_complex", ";".join(filters), "-map", f"[{current}]",
            *audio_map, *_video_encode(settings),
            *_audio_encode(settings),
            "-t", f"{base_duration:.3f}",
            "-y", output_path,
        ]
        run_ffmpeg(args, cancel_event=cancel_event)
        if on_progress:
            on_progress(100.0)
        return output_path
    finally:
        if owns_dir:
            shutil.rmtree(tmpdir, ignore_errors=True)
