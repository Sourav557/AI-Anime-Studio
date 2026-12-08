"""Typed timeline tools used by the recap agent."""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from core.editor.model import Timeline, TimelineClip


class AgentToolError(ValueError):
    """Raised when an agent patch is invalid."""


TOOL_NAMES = (
    "trim_clip",
    "split_clip",
    "move_clip",
    "delete_clip",
    "delete_beat",
    "set_speed",
    "set_volume",
    "set_transition",
    "add_caption",
    "add_title",
    "apply_effect",
    "set_bus",
    "set_jl_cut",
    "insert_broll",
    "reframe_subject",
    "beat_sync",
    "trim_silence",
    "select_music",
    "set_color_grade",
    "set_keyframes",
    "multicam_cut",
    "detect_beats",
    "auto_music",
    "auto_trim_silence",
    "reframe_face",
    "auto_sfx",
    "mute_silences",
    "mute_fillers",
    "export_decision",
    "match_cut",
    "build_montage",
    "select_cutaway",
)


TITLE_PRESETS = {
    "lower_third": {"font_size": 46, "position": "bottom",
                    "color": "#FFFFFF"},
    "big_center": {"font_size": 72, "position": "center",
                   "color": "#FFD166"},
    "minimal_top": {"font_size": 42, "position": "top",
                    "color": "#E8E8F2"},
}


@dataclass
class PatchResult:
    timeline: Timeline
    changes: List[str]
    errors: List[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def _clip(timeline: Timeline, value: Any) -> TimelineClip:
    try:
        clip_id = int(value)
    except (TypeError, ValueError) as exc:
        raise AgentToolError(f"Invalid clip_id: {value!r}") from exc
    clip = timeline.find(clip_id)
    if clip is None:
        raise AgentToolError(f"Clip {clip_id} does not exist.")
    return clip


def _seconds(value: Any, name: str, minimum: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AgentToolError(f"{name} must be a number.") from exc
    return max(minimum, number)


def _apply_one(timeline: Timeline, tool: str, args: Dict[str, Any]) -> str:
    if tool == "trim_clip":
        clip = _clip(timeline, args.get("clip_id"))
        start = args.get("start")
        end = args.get("end")
        if start is None and end is None:
            raise AgentToolError("trim_clip needs start or end.")
        if start is not None:
            clip.trim_start(_seconds(start, "start"))
        if end is not None:
            clip.trim_end(_seconds(end, "end", 0.05))
        timeline._sort()
        return f"trimmed clip {clip.id} to {clip.start:.2f}-{clip.end:.2f}s"

    if tool == "split_clip":
        clip = _clip(timeline, args.get("clip_id"))
        at = _seconds(args.get("at"), "at")
        right = timeline.split(clip.id, at)
        if right is None:
            raise AgentToolError("Split point is outside the clip.")
        return f"split clip {clip.id} at {at:.2f}s"

    if tool == "move_clip":
        clip = _clip(timeline, args.get("clip_id"))
        clip.start = _seconds(args.get("start"), "start")
        if args.get("track") is not None:
            clip.track = max(0, int(args["track"]))
        timeline._sort()
        return f"moved clip {clip.id} to {clip.start:.2f}s"

    if tool == "delete_clip":
        clip = _clip(timeline, args.get("clip_id"))
        timeline.remove(clip.id)
        return f"deleted clip {clip.id}"

    if tool == "delete_beat":
        segment_id = int(args.get("segment_id"))
        victims = [
            clip for clip in timeline.clips
            if getattr(getattr(clip, "original_segment", None), "id", None)
            == segment_id]
        linked = {str(getattr(clip, "linked_audio", "") or "")
                  for clip in victims if getattr(clip, "linked_audio", "")}
        starts = [float(getattr(clip, "start", 0.0)) for clip in victims
                  if getattr(clip, "role", "") == "video"]
        extra = []
        for clip in timeline.clips:
            if clip in victims:
                continue
            same_source = (clip.role == "audio"
                           and str(clip.source_path) in linked)
            same_start = (clip.role in ("audio", "caption")
                          and any(abs(float(clip.start) - start) < 0.06
                                  for start in starts))
            if same_source or same_start:
                extra.append(clip)
        victims.extend(extra)
        if not victims:
            raise AgentToolError(
                f"No timeline clips belong to segment {segment_id}.")
        start = min(float(getattr(clip, "start", 0.0)) for clip in victims)
        end = max(float(getattr(clip, "end", clip.start)) for clip in victims)
        length = max(0.0, end - start)
        for victim in victims:
            timeline.remove(victim.id)
        # Ripple later clips so the gap does not preserve the old duration.
        for clip in timeline.clips:
            if float(getattr(clip, "start", 0.0)) >= end - 0.001:
                clip.start = max(0.0, float(clip.start) - length)
        timeline._sort()
        return (f"ripple-deleted beat {segment_id} ({len(victims)} clip(s), "
                f"{length:.2f}s)")

    if tool == "set_speed":
        clip = _clip(timeline, args.get("clip_id"))
        speed = _seconds(args.get("speed"), "speed", 0.25)
        clip.speed = min(4.0, speed)
        return f"set clip {clip.id} speed to {clip.speed:.2f}x"

    if tool == "set_volume":
        clip = _clip(timeline, args.get("clip_id"))
        clip.volume = min(2.0, _seconds(args.get("volume"), "volume"))
        return f"set clip {clip.id} volume to {clip.volume:.2f}"

    if tool == "set_transition":
        clip = _clip(timeline, args.get("clip_id"))
        clip.transition = min(
            2.0, _seconds(args.get("duration", 0.4), "duration", 0.05))
        clip.transition_style = str(args.get("style", "fade"))
        return f"set transition on clip {clip.id} to {clip.transition:.2f}s"

    if tool == "add_caption":
        start = _seconds(args.get("start", 0.0), "start")
        duration = _seconds(args.get("duration", 2.0), "duration", 0.1)
        text = str(args.get("text", "")).strip()
        if not text:
            raise AgentToolError("add_caption needs text.")
        clip = TimelineClip(
            source_path="", start=start, duration=duration, track=3,
            name="Caption", media_type="caption", role="caption", text=text)
        timeline.add(clip)
        return f"added caption {clip.id} at {start:.2f}s"

    if tool == "add_title":
        start = _seconds(args.get("start", 0.0), "start")
        duration = _seconds(args.get("duration", 3.0), "duration", 0.1)
        text = str(args.get("text", "")).strip()
        if not text:
            raise AgentToolError("add_title needs text.")
        preset = TITLE_PRESETS.get(
            str(args.get("preset", "lower_third")), TITLE_PRESETS["lower_third"])
        clip = TimelineClip(
            source_path="", start=start, duration=duration, track=3,
            name="Title", media_type="caption", role="caption", text=text,
            effects={"title_style": dict(preset)})
        timeline.add(clip)
        return f"added title {clip.id} at {start:.2f}s"

    if tool == "apply_effect":
        clip = _clip(timeline, args.get("clip_id"))
        effects = args.get("effects")
        if not isinstance(effects, dict):
            raise AgentToolError("apply_effect needs an effects object.")
        clip.effects.update({
            str(key): float(value) for key, value in effects.items()
            if isinstance(value, (int, float))})
        return f"applied effects to clip {clip.id}"

    if tool == "set_bus":
        clip = _clip(timeline, args.get("clip_id"))
        if clip.role != "audio":
            raise AgentToolError("set_bus only applies to audio clips.")
        bus = str(args.get("bus", "dialogue"))
        if bus not in ("dialogue", "music", "effects"):
            raise AgentToolError(f"Unknown bus: {bus}")
        clip.audio_bus = bus
        return f"assigned clip {clip.id} to {bus} bus"

    if tool == "set_jl_cut":
        clip = _clip(timeline, args.get("clip_id"))
        if clip.role != "audio":
            raise AgentToolError("set_jl_cut needs an audio clip.")
        mode = str(args.get("mode", "j_cut"))
        offset = _seconds(args.get("offset", 0.12), "offset")
        if mode == "j_cut":
            clip.start = max(0.0, clip.start - offset)
        elif mode == "l_cut":
            clip.duration += offset
        else:
            raise AgentToolError("mode must be j_cut or l_cut.")
        timeline._sort()
        return f"{mode} applied to clip {clip.id} ({offset:.2f}s)"

    if tool == "insert_broll":
        path = str(args.get("path", ""))
        if not path or not os.path.exists(path):
            raise AgentToolError(f"B-roll file not found: {path}")
        start = _seconds(args.get("start", 0.0), "start")
        duration = _seconds(args.get("duration", 1.2), "duration", 0.1)
        clip = TimelineClip(
            source_path=path, start=start, duration=duration, track=1,
            name="B-roll", media_type="video", role="video",
            opacity=float(args.get("opacity", 1.0)))
        timeline.add(clip)
        return f"inserted B-roll {clip.id} at {start:.2f}s"

    if tool == "reframe_subject":
        clip = _clip(timeline, args.get("clip_id"))
        clip.position_x = float(args.get("x", clip.position_x))
        clip.position_y = float(args.get("y", clip.position_y))
        clip.scale = max(1.0, min(2.5, float(args.get("scale", clip.scale))))
        return f"reframed clip {clip.id} at ({clip.position_x:.0f},{clip.position_y:.0f})"

    if tool == "beat_sync":
        bpm = max(30.0, min(240.0, float(args.get("bpm", 120))))
        beat = 60.0 / bpm
        ids = args.get("clip_ids") or []
        targets = ([_clip(timeline, value) for value in ids] if ids
                   else [c for c in timeline.clips if c.role == "video"])
        for clip in targets:
            beats = max(1, round(clip.duration / beat))
            clip.duration = round(beats * beat, 3)
        return f"beat-synced {len(targets)} clip(s) at {bpm:.0f} BPM"

    if tool == "trim_silence":
        clip = _clip(timeline, args.get("clip_id"))
        lead = _seconds(args.get("lead", 0.0), "lead")
        tail = _seconds(args.get("tail", 0.0), "tail")
        if lead:
            clip.trim_start(clip.start + lead)
        if tail:
            clip.trim_end(max(clip.start + 0.05, clip.end - tail))
        return f"trimmed {lead:.2f}s lead / {tail:.2f}s tail from {clip.id}"

    if tool == "select_music":
        path = str(args.get("path", ""))
        if not path or not os.path.exists(path):
            raise AgentToolError(f"Music file not found: {path}")
        clip = TimelineClip(
            source_path=path, start=0.0, duration=timeline.duration,
            track=2, media_type="audio", role="audio", name="Music",
            audio_bus="music", volume=float(args.get("volume", 0.12)),
            duck=True)
        timeline.add(clip)
        return f"added music bed {clip.id}"

    if tool == "set_color_grade":
        clip = _clip(timeline, args.get("clip_id"))
        for key in ("brightness", "contrast", "saturation", "temperature"):
            if key in args:
                clip.effects[key] = float(args[key])
        return f"graded clip {clip.id}"

    if tool == "set_keyframes":
        clip = _clip(timeline, args.get("clip_id"))
        prop = str(args.get("property", ""))
        mapping = {
            "scale": "scale_keyframes", "position": "position_keyframes",
            "opacity": "opacity_keyframes", "volume": "volume_keyframes",
        }
        attr = mapping.get(prop)
        if attr is None:
            raise AgentToolError(f"Unsupported keyframe property: {prop}")
        points = args.get("points")
        if not isinstance(points, list):
            raise AgentToolError("set_keyframes needs points.")
        setattr(clip, attr, [dict(point) for point in points])
        return f"set {len(points)} {prop} keyframes on {clip.id}"

    if tool == "multicam_cut":
        clip = _clip(timeline, args.get("clip_id"))
        if not clip.angles:
            raise AgentToolError("Clip has no multicam angles.")
        at = _seconds(args.get("at"), "at")
        right = timeline.split(clip.id, at)
        target = right or clip
        target.angle_index = int(args.get("angle_index", 1))
        return f"cut clip {clip.id} to angle {target.angle_index} at {at:.2f}s"

    if tool == "detect_beats":
        clip = _clip(timeline, args.get("clip_id"))
        if clip.role != "audio":
            raise AgentToolError("detect_beats needs an audio clip.")
        from core.agent.media_analysis import detect_bpm
        bpm = detect_bpm(clip.source_path)
        if bpm <= 0:
            raise AgentToolError("No beat grid detected.")
        clip.effects["detected_bpm"] = bpm
        return f"detected {bpm:.1f} BPM on clip {clip.id}"

    if tool == "auto_music":
        from core.agent.media_analysis import pick_music
        path = pick_music(
            str(args.get("folder", "")),
            float(args.get("min_seconds", 1.0)),
            str(args.get("mood", "")))
        if not path:
            raise AgentToolError("No usable music file in the folder.")
        clip = TimelineClip(
            source_path=path, start=0.0, duration=timeline.duration,
            track=2, media_type="audio", role="audio", name="Music",
            audio_bus="music", volume=float(args.get("volume", 0.12)),
            duck=True)
        timeline.add(clip)
        return f"selected music {os.path.basename(path)}"

    if tool == "auto_trim_silence":
        clip = _clip(timeline, args.get("clip_id"))
        from core.agent.media_analysis import detect_silence
        try:
            intervals = detect_silence(
                clip.source_path, float(args.get("threshold_db", -40.0)),
                float(args.get("min_seconds", 0.25)))
        except (ValueError, OSError) as exc:
            raise AgentToolError(str(exc)) from exc
        lead = intervals[0][1] if intervals and intervals[0][0] <= 0.05 else 0.0
        tail = (clip.duration - intervals[-1][0]
                if intervals and intervals[-1][1] >= clip.duration - 0.05
                else 0.0)
        if lead:
            clip.trim_start(clip.start + lead)
        if tail:
            clip.trim_end(max(clip.start + 0.05, clip.end - tail))
        return f"silence trim {lead:.2f}s lead / {tail:.2f}s tail"

    if tool == "reframe_face":
        clip = _clip(timeline, args.get("clip_id"))
        from core.agent.media_analysis import detect_faces
        faces = detect_faces(clip.source_path)
        if not faces:
            raise AgentToolError("No face found in the clip source.")
        x, y, width, height = max(faces, key=lambda box: box[2] * box[3])
        clip.scale = max(1.05, min(1.8, float(args.get("scale", 1.15))))
        clip.position_x = -(x + width / 2 - 540)
        clip.position_y = -(y + height / 2 - 960)
        return f"reframed face on clip {clip.id}"

    if tool == "auto_sfx":
        from core.agent.media_analysis import pick_sfx
        path = pick_sfx(str(args.get("folder", "")))
        if not path:
            raise AgentToolError("No usable SFX file in the folder.")
        times = args.get("times")
        if not isinstance(times, list) or not times:
            times = [clip.start for clip in timeline.clips
                     if clip.role == "video" and clip.start > 0][:5]
        for at in times:
            timeline.add(TimelineClip(
                source_path=path, start=_seconds(at, "time"), duration=0.6,
                track=2, media_type="audio", role="audio", name="SFX",
                audio_bus="effects", volume=float(args.get("volume", 0.6))))
        return f"added {len(times)} SFX cue(s)"

    if tool == "mute_silences":
        clip = _clip(timeline, args.get("clip_id"))
        from core.agent.media_analysis import detect_silence
        try:
            intervals = detect_silence(
                clip.source_path, float(args.get("threshold_db", -40.0)),
                float(args.get("min_seconds", 0.25)))
        except (ValueError, OSError) as exc:
            raise AgentToolError(str(exc)) from exc
        if not intervals:
            return f"no silence found in clip {clip.id}"
        points = [{"time": 0.0, "value": clip.volume}]
        for start, end in intervals:
            points.extend([
                {"time": max(0.0, start - 0.02), "value": clip.volume},
                {"time": start, "value": 0.0},
                {"time": end, "value": 0.0},
                {"time": min(clip.duration, end + 0.02), "value": clip.volume},
            ])
        clip.volume_keyframes = points
        return f"muted {len(intervals)} silence interval(s) on {clip.id}"

    if tool == "mute_fillers":
        clip = _clip(timeline, args.get("clip_id"))
        from core.agent.filler import VALID_MODELS, detect_fillers
        model_size = str(args.get("model", "base")).strip().lower()
        if model_size in ("", "default"):
            model_size = "base"
        if model_size not in VALID_MODELS:
            raise AgentToolError(
                f"mute_fillers model must be one of {', '.join(VALID_MODELS)}")
        hits = detect_fillers(clip.source_path, model_size)
        if not hits:
            return f"no fillers found in clip {clip.id}"
        points = [{"time": 0.0, "value": clip.volume}]
        for hit in hits:
            points.extend([
                {"time": max(0.0, hit.start - 0.02), "value": clip.volume},
                {"time": hit.start, "value": 0.0},
                {"time": hit.end, "value": 0.0},
                {"time": min(clip.duration, hit.end + 0.02), "value": clip.volume},
            ])
        clip.volume_keyframes = points
        return f"muted {len(hits)} filler word(s) on {clip.id}"

    if tool == "match_cut":
        from core.agent.editing import match_cut
        return match_cut(
            timeline, args.get("first_id"), args.get("second_id"),
            float(args.get("minimum_similarity", 0.35)))

    if tool == "build_montage":
        from core.agent.editing import build_montage
        return build_montage(
            timeline, args.get("clip_ids") or [],
            float(args.get("shot_seconds", 1.2)))

    if tool == "select_cutaway":
        from core.agent.editing import select_cutaway
        return select_cutaway(
            timeline, str(args.get("folder", "")),
            float(args.get("at", 0.0)), float(args.get("duration", 1.2)))

    if tool == "export_decision":
        timeline.markers.append({
            "kind": "export", "time": 0.0,
            "settings": dict(args),
        })
        return "recorded export decision"

    raise AgentToolError(f"Unknown tool: {tool}")


def apply_patch(timeline: Timeline, steps: List[Dict[str, Any]],
                continue_on_error: bool = False) -> PatchResult:
    working = copy.deepcopy(timeline)
    changes: List[str] = []
    errors: List[str] = []
    if not isinstance(steps, list):
        return PatchResult(working, changes, ["Plan steps must be a list."])
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            errors.append(f"Step {index} is not an object.")
            break
        tool = str(step.get("tool", ""))
        args = step.get("args", {})
        if tool not in TOOL_NAMES:
            errors.append(f"Step {index}: unknown tool {tool!r}.")
            if continue_on_error:
                continue
            break
        if not isinstance(args, dict):
            errors.append(f"Step {index}: args must be an object.")
            if continue_on_error:
                continue
            break
        try:
            changes.append(_apply_one(working, tool, args))
        except AgentToolError as exc:
            errors.append(f"Step {index}: {exc}")
            if continue_on_error:
                continue
            break
    if errors and not continue_on_error:
        return PatchResult(timeline, changes, errors)
    return PatchResult(working, changes, errors)


def tool_catalog() -> str:
    return """Available tools (JSON):
- trim_clip {clip_id, start?, end?}  absolute timeline seconds
- split_clip {clip_id, at}
- move_clip {clip_id, start, track?}
- delete_clip {clip_id}
- delete_beat {segment_id}  removes picture, audio and captions of one beat
- set_speed {clip_id, speed 0.25-4.0}
- set_volume {clip_id, volume 0-2.0}
- set_transition {clip_id, duration, style?}
- add_caption {text, start, duration}
- add_title {text, start, duration, preset: lower_third|big_center|minimal_top}
- apply_effect {clip_id, effects: {brightness, contrast, saturation, fade_in, fade_out}}
- set_bus {clip_id, bus: dialogue|music|effects}
- set_jl_cut {clip_id, mode: j_cut|l_cut, offset}
- insert_broll {path, start, duration, opacity?}
- reframe_subject {clip_id, x?, y?, scale?}
- beat_sync {bpm, clip_ids?}
- trim_silence {clip_id, lead, tail}
- select_music {path, volume}
- set_color_grade {clip_id, brightness?, contrast?, saturation?, temperature?}
- set_keyframes {clip_id, property: scale|position|opacity|volume, points}
- multicam_cut {clip_id, at, angle_index}
- detect_beats {clip_id}
- auto_music {folder, volume?}
- auto_trim_silence {clip_id, threshold_db?, min_seconds?}
- reframe_face {clip_id, scale?}
- auto_sfx {folder, times?, volume?}
- mute_silences {clip_id, threshold_db?, min_seconds?}
- mute_fillers {clip_id, model?}
- export_decision {width?, height?, fps?, format?}
- match_cut {first_id, second_id, minimum_similarity?}
- build_montage {clip_ids, shot_seconds?}
- select_cutaway {folder, at, duration?}
"""
