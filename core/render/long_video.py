"""Long video and comic video render module."""
import logging
import os
from typing import Any, Callable, Dict, List, Optional

from core.ffmpeg_utils import run_ffmpeg, probe, FFmpegError
from core.project import Project, Segment
from core.render.transitions import (
    build_acrossfade_chain, build_xfade_chain, normalize_transition,
)

logger = logging.getLogger(__name__)


def _render_tmp(name: str) -> str:
    """Temp render files under the app data dir, never CWD-relative
    samples/ (which broke renders from a fresh working directory and
    collided across projects)."""
    from core.paths import data_dir
    folder = os.path.join(data_dir(), "render_tmp")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def _effect_filters(segment: Segment, duration: float,
                    width: int = 0, height: int = 0) -> str:
    """Build eq/fade/motion filters from editor clip effects.

    Library effect presets (core.editor.library_presets) store plain
    effect keys here: saturation/contrast/temperature (eq/colorbalance),
    ``vignette`` (0..1), ``shake`` (amplitude scale) and ``zoom_punch``
    (extra zoom fraction). Shake/zoom crop then scale back to the
    canvas, so they need the output ``width``/``height``; without them
    a size-relative scale is emitted. ``blurred_background`` is handled
    by the frame-fill graph in core.editor.render, not this chain.
    """
    data = getattr(segment, "analysis_data", None) or {}
    effects = data.get("effects") or {}
    filters = []
    def _num(key, default):
        value = effects.get(key, default)
        return float(default if value is None else value)

    # Inspector Color tab (M2): color_enabled=0 bypasses the whole
    # grade (eq/colorbalance/hue/vibrance/vignette/LUT) while motion
    # and fade effects below still apply.
    color_on = float(effects.get("color_enabled", 1.0) or 0.0) != 0.0 \
        if "color_enabled" in effects else True
    brightness = _num("brightness", 0.0)
    contrast = _num("contrast", 1.0)
    # saturation=0 is B&W, not "unset" — do not coerce it back to 1.
    saturation = _num("saturation", 1.0)
    gamma = max(0.1, _num("gamma", 1.0))
    temperature = max(-1.0, min(1.0,
                              float(effects.get("temperature", 0.0) or 0.0)))
    tint = max(-1.0, min(1.0, float(effects.get("tint", 0.0) or 0.0)))
    exposure = max(-1.0, min(1.0,
                             float(effects.get("exposure", 0.0) or 0.0)))
    highlights = max(-1.0, min(1.0,
                               float(effects.get("highlights", 0.0) or 0.0)))
    shadows = max(-1.0, min(1.0,
                            float(effects.get("shadows", 0.0) or 0.0)))
    vibrance = max(-1.0, min(1.0,
                             float(effects.get("vibrance", 0.0) or 0.0)))
    hue_shift = max(-180.0, min(180.0,
                                float(effects.get("hue", 0.0) or 0.0)))
    hsl_sat = max(0.0, min(2.0, _num("hsl_saturation", 1.0)))
    if color_on and exposure:
        # Real exposure filter (stops), black level preserved.
        filters.append(f"exposure=exposure={exposure:.3f}:black=0")
    if color_on and (brightness or contrast != 1.0 or saturation != 1.0
                     or gamma != 1.0):
        filters.append(
            f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:"
            f"saturation={saturation:.3f}:gamma={gamma:.3f}")
    warm = temperature * 0.22
    # Tint pushes green<->magenta in midtones; highlights/shadows lift
    # or crush their tonal band via colorbalance (simplified sliders
    # instead of curves/wheels — same underlying filter family).
    balance = {
        "rs": warm + shadows * 0.18
        + float(effects.get("shadows_r", 0.0) or 0.0) * 0.25,
        "gs": shadows * 0.18
        + float(effects.get("shadows_g", 0.0) or 0.0) * 0.25,
        "bs": -warm + shadows * 0.18
        + float(effects.get("shadows_b", 0.0) or 0.0) * 0.25,
        "rm": -tint * 0.12
        + float(effects.get("midtones_r", 0.0) or 0.0) * 0.25,
        "gm": tint * 0.18
        + float(effects.get("midtones_g", 0.0) or 0.0) * 0.25,
        "bm": -tint * 0.12
        + float(effects.get("midtones_b", 0.0) or 0.0) * 0.25,
        "rh": highlights * 0.18
        + float(effects.get("highlights_r", 0.0) or 0.0) * 0.25,
        "gh": highlights * 0.18
        + float(effects.get("highlights_g", 0.0) or 0.0) * 0.25,
        "bh": highlights * 0.18
        + float(effects.get("highlights_b", 0.0) or 0.0) * 0.25,
    }
    if color_on and any(abs(value) > 0.001 for value in balance.values()):
        filters.append("colorbalance=" + ":".join(
            f"{key}={max(-1.0, min(1.0, value)):.3f}"
            for key, value in balance.items()))
    if color_on and (hue_shift or hsl_sat != 1.0):
        # Master HSL: hue rotation + saturation scale.
        filters.append(f"hue=h={hue_shift:.2f}:s={hsl_sat:.3f}")
    if color_on and vibrance:
        filters.append(f"vibrance=intensity={vibrance:.3f}")
    if color_on and effects.get("color_curves"):
        from core.editor.color_curves import curves_filter
        curve = curves_filter(effects.get("color_curves"))
        if curve:
            filters.append(curve)
    lut_path = str(effects.get("lut_path", "") or "")
    if color_on and lut_path and os.path.exists(lut_path):
        escaped = (lut_path.replace("\\", "/").replace(":", "\\:")
                   .replace("'", "\\'"))
        filters.append(f"lut3d=file='{escaped}':interp=tetrahedral")
    vignette = max(0.0, min(1.0, float(effects.get("vignette", 0.0) or 0.0)))
    if color_on and vignette:
        # angle PI/5 (soft) .. PI/2.2 (strong); eval per frame is the
        # filter default and keeps corners stable across sizes.
        angle = 0.63 + vignette * 0.80
        filters.append(f"vignette=angle={angle:.3f}")
    shake = max(0.0, min(2.0, float(effects.get("shake", 0.0) or 0.0)))
    if shake:
        margin = max(8, int(round(24 * shake)))
        amp_x = max(2.0, 10.0 * shake)
        amp_y = max(2.0, 8.0 * shake)
        half = margin // 2
        scale_back = (f"scale={int(width)}:{int(height)}"
                      if width and height
                      else f"scale='iw+{margin}':'ih+{margin}'")
        filters.append(
            f"crop=iw-{margin}:ih-{margin}:"
            f"x='{half}+{amp_x:.1f}*sin(2*PI*t*9)':"
            f"y='{half}+{amp_y:.1f}*cos(2*PI*t*11)',{scale_back}")
    zoom_punch = max(0.0, min(0.6,
                              float(effects.get("zoom_punch", 0.0) or 0.0)))
    if zoom_punch:
        ramp = f"1+{zoom_punch:.3f}*min(t/0.35\\,1)"
        scale_back = (f"scale={int(width)}:{int(height)}"
                      if width and height
                      else "scale='trunc(iw*(" + ramp + ")/2)*2':"
                           "'trunc(ih*(" + ramp + ")/2)*2':eval=frame")
        filters.append(
            f"crop=w='trunc(iw/({ramp})/2)*2':"
            f"h='trunc(ih/({ramp})/2)*2':x='(iw-ow)/2':y='(ih-oh)/2',"
            f"{scale_back}")
    fade_in = max(0.0, float(effects.get("fade_in", 0.0) or 0.0))
    fade_out = max(0.0, float(effects.get("fade_out", 0.0) or 0.0))
    if fade_in:
        filters.append(f"fade=t=in:st=0:d={min(fade_in, duration):.3f}")
    if fade_out:
        filters.append(
            f"fade=t=out:st={max(0.0, duration - fade_out):.3f}:"
            f"d={min(fade_out, duration):.3f}")
    return ("," + ",".join(filters)) if filters else ""


ASPECT_SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920)}


def aspect_size(aspect: str):
    """Delivery size for an explicit aspect ratio, or None for auto."""
    return ASPECT_SIZES.get(str(aspect or "").strip())


def _render_settings(project: Project):
    settings = project.settings
    width = int(settings.get("width", 1920))
    height = int(settings.get("height", 1080))
    # An explicit aspect_ratio wins over stale width/height of the
    # opposite orientation so switching 16:9 <-> 9:16 in settings/CLI
    # actually changes the canvas (custom same-orientation sizes kept).
    size = aspect_size(settings.get("aspect_ratio", ""))
    if size and (width > height) != (size[0] > size[1]):
        width, height = size
    fps = int(settings.get("fps", 25))
    preset = str(settings.get("quality_preset", "Standard (1080p)"))
    if "High" in preset:
        crf = 18
    elif "Draft" in preset:
        crf = 28
    else:
        crf = 23
    return width, height, fps, crf


def render_long_video(
    project: Project,
    output_path: str,
    bgm_path: Optional[str] = None,
    on_progress: Optional[Callable[[float], None]] = None
) -> None:
    """Render final long recap video from segments, TTS audio, and background music."""
    if not project.segments:
        raise ValueError("Project has no segments to render.")

    width, height, fps, crf = _render_settings(project)
    temp_segment_files = []
    total_segs = len(project.segments)

    for idx, seg in enumerate(project.segments):
        seg_out = _render_tmp(f"seg_render_{seg.id}.mp4")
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

        is_image = seg.visual.type == "image"
        output_duration = max(duration, audio_duration)
        effects = _effect_filters(seg, output_duration, width, height)
        if is_image:
            inputs = ["-loop", "1", "-t", str(output_duration), "-i", clip_path]
            if has_tts:
                inputs += ["-i", audio_file]
                filter_complex = (
                    f"[0:v]trim=start=0:end={output_duration},setpts=PTS-STARTPTS,"
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}{effects}[v];"
                    f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                    f"apad=pad_dur={output_duration}[a]")
                args = inputs + [
                    "-filter_complex", filter_complex,
                    "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                    "-c:a", "aac", "-b:a", "192k", "-t", str(output_duration),
                    seg_out]
            else:
                filter_complex = (
                    f"[0:v]trim=start=0:end={output_duration},setpts=PTS-STARTPTS,"
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}{effects}[v]")
                args = inputs + [
                    "-filter_complex", filter_complex, "-map", "[v]",
                    "-an", "-c:v", "libx264", "-preset", "medium",
                    "-crf", str(crf), "-t", str(output_duration), seg_out]
        elif has_tts:
            filter_complex = (
                f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}{effects}[v];"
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
                "-crf", str(crf),
                "-c:a", "aac",
                "-b:a", "192k",
                "-t", str(max(duration, audio_duration)),
                seg_out
            ]
        else:
            filter_complex = (
                f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}{effects}[v]"
            )
            args = [
                "-i", clip_path,
                "-filter_complex", filter_complex,
                "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
                "-preset", "medium", "-crf", str(crf), "-c:a", "aac",
                "-b:a", "192k", "-t", str(duration), seg_out
            ]

        logger.info(f"Rendering segment {seg.id}/{total_segs}")
        run_ffmpeg(args)

        if on_progress:
            on_progress(((idx + 1) / total_segs) * 80.0)

    list_file_path = _render_tmp("concat_list.txt")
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

def _filter_path(path: str) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _ambient_bed() -> str:
    """Create a quiet original ambience bed when the project has no licensed BGM."""
    path = _render_tmp("comic_ambient.wav")
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    expression = (
        "0.035*sin(2*PI*55*t)+0.018*sin(2*PI*110*t)"
        "+0.010*sin(2*PI*164.81*t)"
    )
    run_ffmpeg([
        "-f", "lavfi", "-i", f"aevalsrc={expression}:s=48000:d=12",
        "-af", "lowpass=f=900,afade=t=in:st=0:d=1.5,afade=t=out:st=10.5:d=1.5",
        "-c:a", "pcm_s16le", path,
    ])
    return path


def _render_comic_title(project: Project, width: int, height: int, fps: int) -> str:
    from PIL import Image, ImageDraw, ImageFont

    title = str(project.settings.get("series_title") or project.name or "RECAP")
    image = Image.new("RGB", (width, height), (10, 12, 18))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", max(42, height // 12))
        small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", max(22, height // 36))
    except OSError:
        font = ImageFont.load_default()
        small = font
    box = draw.textbbox((0, 0), title, font=font)
    draw.text(((width - (box[2] - box[0])) / 2, height * 0.38), title,
              fill=(245, 245, 245), font=font)
    subtitle = "ANIME AI STUDIO"
    box = draw.textbbox((0, 0), subtitle, font=small)
    draw.text(((width - (box[2] - box[0])) / 2, height * 0.52), subtitle,
              fill=(160, 170, 190), font=small)
    path = _render_tmp("comic_title.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    out = _render_tmp("comic_title.mp4")
    run_ffmpeg([
        "-loop", "1", "-i", path,
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-vf", f"scale={width}:{height},fade=t=in:st=0:d=0.25,fade=t=out:st=1.35:d=0.25",
        "-t", "1.6", "-r", str(fps),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "192k", "-shortest", out,
    ])
    return out


def comic_panel_filter(width: int, height: int, duration: float,
                       fps: int, caption_filter: str = "") -> str:
    """Filter graph: blurred stage + panel centered and filling the frame.

    Root cause of the old "panel stuck at the top" bug: the foreground
    was scaled *inside* an 82%-of-canvas box, then padded to that box
    with a fixed ``24:24`` offset. A wide panel scaled to box width is
    far shorter than the tall box, so pad pinned it to the box top and
    the centered overlay faithfully centered the mostly-empty box.
    Now the panel scales to the full canvas (full width on 9:16, full
    height on 16:9) and pad centers it with (ow-iw)/2:(oh-ih)/2 over
    the blurred background.
    """
    total_frames = max(1, int(duration * fps))
    # Compose at 2x and zoom down to the delivery size. A 1:1 zoompan
    # produces visible 1-pixel jitter on slow moves.
    work_w = max(2, width * 2)
    work_h = max(2, height * 2)
    return (
        f"[0:v]scale={work_w}:{work_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={work_w}:{work_h},boxblur=64:3,eq=brightness=-0.12:saturation=0.75[bg];"
        f"[0:v]scale={work_w}:{work_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
        f"format=yuva420p,"
        f"pad={work_w}:{work_h}:(ow-iw)/2:(oh-ih)/2:color=black@0.0[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,"
        f"zoompan=z='min(zoom+0.0006,1.07)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s={width}x{height}:fps={fps},"
        f"fade=t=in:st=0:d=0.2,fade=t=out:st={max(0, duration - 0.2):.3f}:d=0.2"
        f"{caption_filter},format=yuv420p[v];"
        f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,"
        f"aresample=48000,aformat=channel_layouts=stereo[a]"
    )


def _comic_boundary_transitions(project: Project, file_count: int,
                                has_title: bool) -> Optional[List[dict]]:
    """Boundary transitions from ``settings['auto_edit']['transitions']``.

    The list holds one ``{style, duration}`` entry per segment boundary
    (between segment i and i + 1); when a title card is present its
    boundary into the first segment is a 0.3s dissolve prepended here.
    A list long enough to cover every file boundary (title included)
    is used as-is, so callers may also plan the title boundary
    themselves.  Short lists are padded with cuts.  Returns None when
    no transitions are configured (caller keeps the concat-copy join).
    """
    auto_edit = project.settings.get("auto_edit")
    if not isinstance(auto_edit, dict):
        return None
    raw = auto_edit.get("transitions")
    if not isinstance(raw, (list, tuple)) or not raw:
        return None
    boundaries = file_count - 1
    if boundaries < 1:
        return None
    entries = []
    for entry in raw:
        if isinstance(entry, dict):
            entries.append({
                "style": normalize_transition(
                    entry.get("style", entry.get("name"))),
                "duration": entry.get("duration"),
            })
        elif isinstance(entry, str):
            entries.append({"style": normalize_transition(entry),
                            "duration": None})
        elif isinstance(entry, (list, tuple)) and entry:
            entries.append({
                "style": normalize_transition(entry[0]),
                "duration": entry[1] if len(entry) > 1 else None,
            })
        else:
            entries.append({"style": "cut", "duration": 0.0})
    if has_title and len(entries) < boundaries:
        entries = [{"style": "dissolve", "duration": 0.3}] + entries
    entries = entries[:boundaries]
    while len(entries) < boundaries:
        entries.append({"style": "cut", "duration": 0.0})
    return entries


def _join_comic_segments(segment_files: List[str], durations: List[float],
                         transitions: List[dict], output_path: str,
                         crf: int) -> float:
    """Re-encode join with xfade video + acrossfade audio transitions.

    Writes to a sibling temp file and atomically replaces the output,
    so a failed join never clobbers a previous render.  Returns the
    joined duration (sum of segments minus transition overlaps).
    """
    # Trust probed durations over planned ones: xfade offsets must
    # match the actual frames on disk.
    actual = []
    for path, planned in zip(segment_files, durations):
        try:
            probed = float(probe(path).get("duration") or 0.0)
        except FFmpegError:
            probed = 0.0
        actual.append(probed if probed > 0.1 else max(0.1, planned))
    video_graph, total, video_label = build_xfade_chain(
        actual, transitions, out_label="vout")
    audio_graph, _audio_total, audio_label = build_acrossfade_chain(
        actual, transitions, out_label="aout")
    inputs: List[str] = []
    for path in segment_files:
        inputs += ["-i", path]
    joined = f"{output_path}.joined.mp4"
    try:
        run_ffmpeg(inputs + [
            "-filter_complex", f"{video_graph};{audio_graph}",
            "-map", f"[{video_label}]", "-map", f"[{audio_label}]",
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total:.3f}", "-movflags", "+faststart", joined,
        ])
        if not os.path.exists(joined) or os.path.getsize(joined) < 1024:
            raise FFmpegError(f"Transition join produced no output: {joined}")
        os.replace(joined, output_path)
    finally:
        if os.path.exists(joined):
            try:
                os.remove(joined)
            except OSError:
                pass
    return total


def _concat_comic_segments(segment_files: List[str],
                           output_path: str) -> None:
    """Original concat-copy join (no transitions configured)."""
    list_file_path = _render_tmp("comic_concat_list.txt")
    with open(list_file_path, "w", encoding="utf-8") as f:
        for sf in segment_files:
            abs_sf = os.path.abspath(sf).replace("\\", "/")
            f.write(f"file '{abs_sf}'\n")
    try:
        logger.info("Concatenating %d comic segments into %s",
                    len(segment_files), output_path)
        run_ffmpeg([
            "-f", "concat", "-safe", "0", "-i", list_file_path,
            "-c", "copy", "-movflags", "+faststart", output_path,
        ])
    finally:
        if os.path.exists(list_file_path):
            try:
                os.remove(list_file_path)
            except OSError:
                pass


def _mix_bgm(output_path: str, bgm: str) -> None:
    """Mix BGM under narration with sidechain ducking.

    The bed sits at volume 0.18 when nobody speaks (title card, pauses)
    and the narration sidechain (threshold 0.03, ratio 8, attack 20ms,
    release 400ms) pulls it roughly 12dB under the voice while narration
    plays: voice RMS after loudnorm is ~-16dBFS, ~14.5dB above the
    threshold, so gain reduction is ~(1 - 1/8) * 14.5 ~= 12.7dB.
    Falls back to the old flat volume=0.07 mix if the ducking graph
    fails for any reason.  Either way the mix lands in a temp file and
    atomically replaces the output.
    """
    mixed = f"{output_path}.mixed.mp4"
    ducking_graph = (
        "[0:a]aresample=48000,aformat=channel_layouts=stereo,"
        "asplit=2[voice][sc];"
        "[1:a]aresample=48000,aformat=channel_layouts=stereo,"
        "volume=0.18[bg];"
        "[bg][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:"
        "release=400[ducked];"
        "[voice][ducked]amix=inputs=2:duration=first:"
        "dropout_transition=0:normalize=0,alimiter=limit=0.97[a]"
    )
    flat_graph = (
        "[1:a]volume=0.07[bg];"
        "[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0[a]"
    )
    for label, graph in (("ducking", ducking_graph), ("flat", flat_graph)):
        try:
            run_ffmpeg([
                "-i", output_path,
                "-stream_loop", "-1", "-i", str(bgm),
                "-filter_complex", graph,
                "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", "-movflags", "+faststart", mixed,
            ])
            if not os.path.exists(mixed) or os.path.getsize(mixed) < 1024:
                raise FFmpegError(f"BGM {label} mix produced no output")
            os.replace(mixed, output_path)
            return
        except FFmpegError:
            logger.warning("BGM %s mix failed; %s", label,
                           "falling back to flat mix"
                           if label == "ducking" else "keeping unmixed audio",
                           exc_info=True)
            if os.path.exists(mixed):
                try:
                    os.remove(mixed)
                except OSError:
                    pass
            if label == "flat":
                raise


def render_comic_video(
    project: Project,
    output_path: str,
    on_progress: Optional[Callable[[float], None]] = None
) -> None:
    """Render a polished comic recap with blurred stage, captions and restrained motion."""
    if not project.segments:
        raise ValueError("Project has no segments to render.")

    width, height, fps, crf = _render_settings(project)
    temp_segment_files = []
    segment_durations: List[float] = []
    has_title = bool(project.settings.get("comic_title_card", True))
    if has_title:
        temp_segment_files.append(_render_comic_title(project, width, height, fps))
        segment_durations.append(1.6)
    total_segs = len(project.segments)
    show_captions = bool(project.settings.get("comic_captions", True))

    for idx, seg in enumerate(project.segments):
        seg_out = _render_tmp(f"comic_seg_{seg.id}.mp4")
        temp_segment_files.append(seg_out)

        image_path = seg.visual.file
        if not image_path or not os.path.exists(image_path):
            raise FileNotFoundError(f"Segment {seg.id} image file not found: {image_path}")

        audio_file = seg.audio.file
        duration = max(1.0, float(seg.audio.duration or 5.0))
        has_audio = audio_file and os.path.exists(audio_file)
        if not has_audio:
            audio_file = _render_tmp(f"silent_{seg.id}.wav")
            run_ffmpeg([
                "-f", "lavfi", "-i",
                f"anullsrc=r=48000:cl=stereo:duration={duration}", audio_file])

        caption_filter = ""
        if show_captions and seg.narration.strip():
            from core.render.captions import generate_comic_captions
            ass_path = _render_tmp(f"comic_caption_{seg.id}.ass")
            generate_comic_captions(
                seg.narration, duration, ass_path, width, height)
            caption_filter = f",ass=filename='{_filter_path(ass_path)}'"

        filter_complex = comic_panel_filter(
            width, height, duration, fps, caption_filter)

        args = [
            "-loop", "1",
            "-i", image_path,
            "-i", audio_file,
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-color_range", "tv",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{duration:.3f}",
            seg_out
        ]

        logger.info("Rendering polished comic segment %s/%s", seg.id, total_segs)
        run_ffmpeg(args)
        segment_durations.append(duration)

        if on_progress:
            on_progress(((idx + 1) / total_segs) * 80.0)

    transitions = _comic_boundary_transitions(
        project, len(temp_segment_files), has_title)
    if transitions is not None and len(temp_segment_files) > 1:
        try:
            joined_duration = _join_comic_segments(
                temp_segment_files, segment_durations, transitions,
                output_path, crf)
            logger.info(
                "Joined %d comic segments with transitions (%.2fs) into %s",
                len(temp_segment_files), joined_duration, output_path)
        except FFmpegError:
            # Never lose a finished recap over a transition graph: the
            # segments are already rendered, so fall back to hard cuts.
            logger.warning(
                "Transition join failed; falling back to concat-copy",
                exc_info=True)
            _concat_comic_segments(temp_segment_files, output_path)
    else:
        _concat_comic_segments(temp_segment_files, output_path)
    if on_progress:
        on_progress(90.0)

    bgm = project.settings.get("comic_bgm")
    if not bgm and bool(project.settings.get("comic_ambient_bed", True)):
        bgm = _ambient_bed()
    if bgm and os.path.exists(str(bgm)):
        _mix_bgm(output_path, str(bgm))

    for sf in temp_segment_files:
        if os.path.exists(sf):
            try:
                os.remove(sf)
            except OSError:
                pass

    if on_progress:
        on_progress(100.0)
    logger.info(f"Comic render complete: {output_path}")
