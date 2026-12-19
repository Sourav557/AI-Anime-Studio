"""Explainer render: original scenes + narration (one voice only).

Stage 1 renders each selected scene slice to a cached segment file
(checkpoint/resume, smart-crop or blur-background framing, original audio
kept). Stage 2 assembles with xfade transitions by beat grammar, burned
karaoke-phrase ASS captions, a title/hook overlay, and loudness
normalisation. Output is written atomically (tmp + replace).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.explainer.analysis import ExplainerError, Progress, check_cancel
from core.ffmpeg_utils import tool_path

ASPECTS = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1080, 1080)}
# One voice only (playbook hard rule): original dialogue under narration
# is a defect, so mute is the default everywhere. Duck is opt-in
# ambience: -26 dB base level + dialogue-band notch + hard sidechain,
# targeting original speech >=28-32 dB below narration (unintelligible).
DEFAULT_ORIGINAL_AUDIO = "mute"
DUCK_LEVEL = 0.05
DUCK_CHAIN = (
    "volume=0.05,"
    "equalizer=f=1200:width_type=o:width=2:g=-18,"
    "equalizer=f=300:width_type=o:width=1.5:g=-10,"
    "equalizer=f=3400:width_type=o:width=1.5:g=-10")
TRANSITION_SECONDS = 0.35


def _run_ffmpeg(args: List[str], duration: float = 0.0,
                progress: Optional[Callable[[float], None]] = None,
                cancel: Optional[threading.Event] = None) -> None:
    cmd = [tool_path("ffmpeg"), "-y", "-v", "error", "-progress",
           "pipe:1", "-nostats"] + args
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    stderr: List[str] = []

    def drain() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr.append(line)

    thread = threading.Thread(target=drain, daemon=True)
    thread.start()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if cancel is not None and cancel.is_set():
                proc.terminate()
                proc.wait(timeout=10)
                raise ExplainerError("Cancelled by user.")
            if progress and duration > 0 and line.startswith("out_time_ms="):
                try:
                    done = int(line.split("=", 1)[1]) / 1_000_000.0
                    progress(max(0.0, min(1.0, done / duration)))
                except ValueError:
                    pass
        proc.wait()
    finally:
        thread.join(timeout=2)
    if proc.returncode != 0:
        raise ExplainerError(
            "ffmpeg failed: " + "".join(stderr)[-600:])


def _framing_filter(width: int, height: int, vertical_mode: str,
                    crop_center_x: float,
                    crop_center_x_end: Optional[float] = None,
                    duration: float = 0.0) -> str:
    if vertical_mode == "blur":
        return (f"split[a][b];[a]scale={width}:{height}:"
                f"force_original_aspect_ratio=increase,"
                f"crop={width}:{height},gblur=sigma=28,eq=brightness=-0.08"
                f"[bg];[b]scale={width}:{height}:"
                f"force_original_aspect_ratio=decrease[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2")
    # Smart crop around the saliency centroid; when the subject
    # drifts across the shot, the crop window tracks it linearly
    # instead of cutting the subject out of the 9:16 frame.
    if crop_center_x_end is not None and duration > 0.5 and \
            abs(crop_center_x_end - crop_center_x) > 0.04:
        cx = (f"({crop_center_x:.3f}+({crop_center_x_end:.3f}-"
              f"{crop_center_x:.3f})*min(1,t/{duration:.3f}))")
    else:
        cx = f"{crop_center_x:.3f}"
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:"
            f"x='max(0,min(iw-{width},iw*{cx}-{width}/2))':"
            f"y='(ih-{height})/2'")


def render_segment(source: str, segment: Dict[str, Any], out_path: Path,
                   width: int, height: int, vertical_mode: str = "crop",
                   has_audio: bool = True, fps: int = 30,
                   cancel: Optional[threading.Event] = None) -> Path:
    """One scene slice, normalised; cached by content+params hash."""
    key = hashlib.sha256(json.dumps(
        {"v": 4, "src": source, "in": segment["in"], "out": segment["out"],
         "speed": segment["speed"], "duration": segment["duration"],
         "w": width, "h": height, "mode": vertical_mode,
         "cx": segment.get("crop_center_x", 0.5),
         "cxe": segment.get("crop_center_x_end")},
        sort_keys=True).encode()).hexdigest()[:20]
    cached = out_path.parent / f"seg_{key}.mp4"
    if cached.is_file() and cached.stat().st_size > 1024:
        return cached
    out_path.parent.mkdir(parents=True, exist_ok=True)
    span = max(0.1, segment["out"] - segment["in"])
    # Segment file must actually last segment["duration"]: deriving
    # speed from span/duration prevents xfade assembly collapsing
    # (video 18s under 42s of audio in the refined v3 first render).
    speed = max(0.2, min(1.8, span / max(0.1, segment["duration"])))
    video = (f"setpts=PTS/{speed:.4f},fps={fps},"
             + _framing_filter(
                 width, height, vertical_mode,
                 float(segment.get("crop_center_x", 0.5)),
                 segment.get("crop_center_x_end"),
                 float(segment.get("duration", 0)))
             + ",setsar=1,format=yuv420p")
    args = ["-ss", f"{segment['in']:.3f}", "-t", f"{span:.3f}",
            "-i", source]
    if has_audio:
        tempo = max(0.5, min(2.0, speed))
        args += ["-filter_complex",
                 f"[0:v]{video}[v];[0:a]atempo={tempo:.4f},"
                 f"aresample=48000[a]",
                 "-map", "[v]", "-map", "[a]"]
    else:
        args += ["-filter_complex",
                 f"[0:v]{video}[v];"
                 f"anullsrc=r=48000:cl=stereo,atrim=0:{segment['duration']:.3f}[a]",
                 "-map", "[v]", "-map", "[a]"]
    tmp = cached.with_suffix(".tmp.mp4")
    args += ["-t", f"{segment['duration']:.3f}", "-c:v", "libx264",
             "-preset", "medium", "-crf", "18", "-c:a", "aac",
             "-b:a", "160k", "-ar", "48000", "-ac", "2", str(tmp)]
    _run_ffmpeg(args, duration=float(segment["duration"]), cancel=cancel)
    os.replace(tmp, cached)
    return cached


# ------------------------------------------------------------------ captions
def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(segments: Sequence[Dict[str, Any]], width: int, height: int,
              title: str = "") -> str:
    """Karaoke-phrase captions: 4-6 word phrases, per-word \\k timing."""
    font_size = 54 if height > width else 44
    margin_v = int(height * (0.16 if height > width else 0.07))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,{font_size},&H00FFFFFF,&H0000D7FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,{margin_v},1
Style: Title,DejaVu Sans,{int(font_size * 1.15)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,2,8,40,40,{int(height * 0.06)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: List[str] = []
    if title:
        events.append(
            f"Dialogue: 1,{_ass_time(0.15)},{_ass_time(2.8)},Title,,0,0,0,,"
            f"{{\\fad(250,400)}}{_ass_escape(title)}")
    cursor = 0.0
    trans_so_far = 0.0
    for index, seg in enumerate(segments):
        start = cursor - trans_so_far
        trans_so_far += float(seg.get("transition_seconds",
                                      TRANSITION_SECONDS)) \
            if index < len(segments) - 1 else 0.0
        narration = float(seg.get("narration_seconds")
                          or max(0.5, seg["duration"] - 0.4))
        words = str(seg.get("narration", "")).split()
        if words:
            # Word timings from TTS alignment when available; else
            # character-weighted estimate. Phrases merge until they
            # display >=0.85s and stay <=42 chars (readability gate).
            timings = seg.get("word_timings") or []
            total_chars = sum(len(w) + 1 for w in words)
            word_seconds = []
            for wi, w in enumerate(words):
                if wi < len(timings):
                    word_seconds.append(max(
                        0.12, float(timings[wi].get("end", 0))
                        - float(timings[wi].get("start", 0))))
                else:
                    word_seconds.append(
                        narration * (len(w) + 1) / max(1, total_chars))
            phrases, current, current_seconds = [], [], 0.0
            for w, ws in zip(words, word_seconds):
                current.append((w, ws))
                current_seconds += ws
                _chars = len(" ".join(x for x, _ in current))
                if current_seconds >= max(1.0, _chars / 16.0) and \
                        _chars >= 16:
                    phrases.append(current)
                    current, current_seconds = [], 0.0
            if current:
                if phrases and current_seconds < 0.7:
                    phrases[-1].extend(current)
                else:
                    phrases.append(current)
            phrase_start = start
            # v13: distribute the beat's caption window across
            # phrases proportionally; borrowing the tail made
            # phrases overlap the next beat (v13 first render
            # captions=0 from 40+ overlaps).
            beat_window = min(
                narration + 0.2,
                float(seg.get("beat_duration") or seg["duration"]))
            total_ws = sum(ws for ph in phrases for _w, ws in ph) or 1
            for pi, phrase in enumerate(phrases):
                seg_end = start + beat_window
                remaining = seg_end - phrase_start
                left = len(phrases) - pi - 1
                share = beat_window * sum(
                    ws for _w, ws in phrase) / total_ws
                phrase_seconds = max(
                    0.25, min(share, remaining - 0.3 * left))
                karaoke = "".join(
                    "{\\k%d}%s " % (
                        max(8, int(round(100 * ws))), _ass_escape(w))
                    for w, ws in phrase).strip()
                events.append(
                    f"Dialogue: 0,{_ass_time(phrase_start)},"
                    f"{_ass_time(phrase_start + phrase_seconds)},"
                    f"Caption,,0,0,0,,{karaoke}")
                phrase_start += phrase_seconds
        cursor += float(seg["duration"])
    return header + "\n".join(events) + "\n"


def _ass_escape(text: str) -> str:
    return (str(text).replace("\\", "\\\\").replace("{", "(")
            .replace("}", ")").replace("\n", " "))


# ------------------------------------------------------------------ assembly
def _video_duration(path: Path, fallback: float) -> float:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=duration", "-of", "csv=p=0",
             str(path)], capture_output=True, text=True, timeout=30)
        value = float(out.stdout.strip())
        return value if value > 0 else fallback
    except (ValueError, OSError, subprocess.SubprocessError):
        return fallback


def assemble(segment_files: Sequence[Path], segments: Sequence[Dict[str, Any]],
             narration_files: Sequence[Path], output: str,
             width: int, height: int, title: str = "",
             original_audio: str = DEFAULT_ORIGINAL_AUDIO, bgm: str = "",
             work_dir: Optional[Path] = None,
             progress: Progress = None,
             cancel: Optional[threading.Event] = None) -> Dict[str, Any]:
    """Xfade assembly + captions + sidechain ducking + loudnorm, atomic."""
    if not segment_files:
        raise ExplainerError("No segments to render.")
    work = Path(work_dir or Path(output).parent)
    work.mkdir(parents=True, exist_ok=True)
    # Xfade offsets must use ACTUAL segment durations: one segment
    # 0.67s shorter than planned pushed a later offset past the end
    # of the chained stream and truncated the whole video there.
    actual = [_video_duration(Path(p), float(s["duration"]))
              for p, s in zip(segment_files, segments)]
    segments = [dict(s, duration=a) for s, a in zip(segments, actual)]
    ass_path = work / f"captions_{width}x{height}.ass"
    ass_path.write_text(build_ass(segments, width, height, title),
                        encoding="utf-8")
    inputs: List[str] = []
    for path in segment_files:
        inputs += ["-i", str(path)]
    narration_base = len(segment_files)
    for path in narration_files:
        inputs += ["-i", str(path)]
    bgm_index = None
    if bgm and os.path.isfile(bgm):
        bgm_index = narration_base + len(narration_files)
        inputs += ["-stream_loop", "-1", "-i", bgm]

    filters: List[str] = []
    # Normalise timebase/fps per segment: xfade silently collapses
    # the chain (19s video under 36s audio) when segment MP4s carry
    # differing timebases from setpts speed changes.
    for i in range(len(segment_files)):
        filters.append(f"[{i}:v]settb=AVTB,fps=30,format=yuv420p[v{i}]")
    # Video: xfade chain by beat grammar.
    if len(segment_files) == 1:
        filters.append("[v0]null[vx]")
        video_label = "vx"
    else:
        offset = 0.0
        label = "v0"
        for i in range(1, len(segment_files)):
            trans = float(segments[i - 1].get(
                "transition_seconds", TRANSITION_SECONDS))
            offset += float(segments[i - 1]["duration"]) - trans
            transition = segments[i].get("transition", "dissolve")
            out_label = f"vx{i}"
            filters.append(
                f"[{label}][v{i}]xfade=transition={transition}:"
                f"duration={trans:.3f}:offset={offset:.3f}"
                f"[{out_label}]")
            label = out_label
        video_label = label
    ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
    filters.append(f"[{video_label}]ass='{ass_escaped}'[vout]")

    total = sum(float(s["duration"]) for s in segments) - sum(
        float(s.get("transition_seconds", TRANSITION_SECONDS))
        for s in segments[:-1])
    starts: List[float] = []
    cursor = 0.0
    trans_so_far = 0.0
    for i, seg in enumerate(segments):
        starts.append(cursor - trans_so_far)
        if i < len(segments) - 1:
            trans_so_far += float(seg.get(
                "transition_seconds", TRANSITION_SECONDS))
        cursor += float(seg["duration"])

    # Narration bus (the sidechain key).
    narration_labels = []
    placed = set()
    for i, start in enumerate(starts):
        n_idx = int(segments[i].get("narration_index", i))
        if n_idx in placed or n_idx >= len(narration_files):
            continue
        placed.add(n_idx)
        label = f"n{n_idx}"
        filters.append(
            f"[{narration_base + n_idx}:a]aresample=48000,"
            f"adelay={int(start * 1000)}:all=1[{label}]")
        narration_labels.append(label)
    if len(narration_labels) == 1:
        filters.append(f"[{narration_labels[0]}]anull[narr]")
    else:
        filters.append(
            "".join(f"[{label}]" for label in narration_labels)
            + f"amix=inputs={len(narration_labels)}:normalize=0[narr]")
    keys = ["narr_out"]
    if original_audio == "duck":
        keys.append("key_orig")
    if bgm_index is not None:
        keys.append("key_bgm")
    if len(keys) == 1:
        filters.append("[narr]anull[narr_out]")
    else:
        filters.append(f"[narr]asplit={len(keys)}"
                       + "".join(f"[{k}]" for k in keys))

    mix_labels = ["narr_out"]
    if original_audio != "mute":
        orig_labels = []
        for i, start in enumerate(starts):
            label = f"o{i}"
            filters.append(
                f"[{i}:a]aresample=48000,"
                f"adelay={int(start * 1000)}:all=1[{label}]")
            orig_labels.append(label)
        if len(orig_labels) == 1:
            filters.append(f"[{orig_labels[0]}]anull[orig]")
        else:
            filters.append(
                "".join(f"[{label}]" for label in orig_labels)
                + f"amix=inputs={len(orig_labels)}:normalize=0[orig]")
        if original_audio == "duck":
            filters.append(
                f"[orig]{DUCK_CHAIN}[orig_lvl];"
                f"[orig_lvl][key_orig]sidechaincompress="
                f"threshold=0.01:ratio=20:attack=5:release=800:"
                f"makeup=1[orig_ducked]")
            mix_labels.append("orig_ducked")
        else:
            filters.append("[orig]volume=0.8[orig_lvl]")
            mix_labels.append("orig_lvl")
    if bgm_index is not None:
        filters.append(
            f"[{bgm_index}:a]aresample=48000,atrim=0:{total:.3f},"
            f"volume=0.16[bgm_lvl];"
            f"[bgm_lvl][key_bgm]sidechaincompress=threshold=0.02:"
            f"ratio=8:attack=25:release=500:makeup=1[bgm_ducked]")
        mix_labels.append("bgm_ducked")
    else:
        # v9 procedural mood pad + v13 climax swell arc: level
        # rises into the climax beat, falls for the cliffhanger.
        climax_at = next(
            (starts[i] for i, seg in enumerate(segments)
             if seg.get("role") == "climax"), total * 0.7)
        swell = (f"volume='0.028+0.045*exp(-pow(t-{climax_at:.2f},2)"
                 f"/32)':eval=frame")
        filters.append(
            f"sine=frequency=110:duration={total:.3f}[pad1];"
            f"sine=frequency=164.81:duration={total:.3f}[pad2];"
            f"sine=frequency=220:duration={total:.3f}[pad3];"
            f"sine=frequency=329.63:duration={total:.3f}[pad4];"
            "[pad1][pad2][pad3][pad4]amix=inputs=4:normalize=0,"
            f"lowpass=f=700,{swell},"
            f"afade=t=in:st=0:d=2,afade=t=out:st={max(0,total-3):.2f}:d=3"
            "[bgm_pad]")
        mix_labels.append("bgm_pad")
    # v9 transition whoosh SFX: short filtered noise bursts at
    # segment starts (except first), very low level.
    sfx_labels = []
    for i, start in enumerate(starts[1:], start=1):
        # v13: whoosh only on arc-role turns, not every multi-shot
        # cut (10 lines x 3 shots would whoosh constantly).
        if segments[i].get("role") == segments[i - 1].get("role"):
            continue
        if i > 24:
            break
        lab = f"sfx{i}"
        filters.append(
            f"anoisesrc=d=0.35:c=pink:a=0.5,bandpass=f=900:w=600,"
            f"afade=t=in:st=0:d=0.12,afade=t=out:st=0.18:d=0.17,"
            f"volume=0.05,adelay={int(max(0,start-0.1)*1000)}:all=1[{lab}]")
        sfx_labels.append(lab)
    if sfx_labels:
        filters.append("".join(f"[{l}]" for l in sfx_labels)
                       + f"amix=inputs={len(sfx_labels)}:normalize=0[sfxbus]")
        mix_labels.append("sfxbus")
    filters.append(
        "".join(f"[{label}]" for label in mix_labels)
        + f"amix=inputs={len(mix_labels)}:normalize=0,"
        + f"atrim=0:{total:.3f},"
        + "loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    args = inputs + ["-filter_complex", ";".join(filters),
                     "-map", "[vout]", "-map", "[aout]",
                     "-t", f"{total:.3f}", "-c:v", "libx264",
                     "-preset", "medium", "-crf", "18",
                     "-pix_fmt", "yuv420p", "-r", "30",
                     "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                     "-movflags", "+faststart", str(tmp)]

    def _progress(frac: float) -> None:
        if progress:
            progress("render", 0.88 + 0.11 * frac,
                     f"Assembling {width}x{height}")

    try:
        _run_ffmpeg(args, duration=total, progress=_progress, cancel=cancel)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, out)
    return {"path": str(out), "duration": round(total, 3),
            "width": width, "height": height,
            "captions": str(ass_path)}


def render_explainer(source: str, segments: List[Dict[str, Any]],
                     narration_files: Sequence[Path], output: str,
                     aspect: str = "16:9", title: str = "",
                     original_audio: str = DEFAULT_ORIGINAL_AUDIO, bgm: str = "",
                     vertical_mode: str = "crop", has_audio: bool = True,
                     work_dir: Optional[Path] = None,
                     progress: Progress = None,
                     cancel: Optional[threading.Event] = None
                     ) -> Dict[str, Any]:
    width, height = ASPECTS.get(aspect, ASPECTS["16:9"])
    work = Path(work_dir or Path(output).parent / "explainer_work")
    seg_dir = work / f"segments_{width}x{height}"
    files: List[Path] = []
    for i, seg in enumerate(segments):
        check_cancel(cancel)
        files.append(render_segment(
            source, seg, seg_dir / f"beat_{i:03d}.mp4", width, height,
            vertical_mode=vertical_mode, has_audio=has_audio, cancel=cancel))
        if progress:
            progress("render", 0.84 + 0.04 * (i + 1) / len(segments),
                     f"Scene {i + 1}/{len(segments)} ({aspect})")
    return assemble(files, segments, narration_files, output, width, height,
                    title=title, original_audio=original_audio, bgm=bgm,
                    work_dir=work, progress=progress, cancel=cancel)
