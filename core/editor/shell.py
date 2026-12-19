"""M3 shell logic: aspect/mode presets, resolution-mismatch decisions,
project-level missing-media relink, adjustment layers and compound clips.

Pure and UI-free so dialogs, the timeline and tests share one contract.
"""
from __future__ import annotations

import copy
import os
import re
from typing import Dict, List, Optional, Tuple

from core.editor.model import Timeline, TimelineClip

# (aspect, label, use-case, width, height)
ASPECT_PRESETS: List[Tuple[str, str, str, int, int]] = [
    ("16:9", "16:9", "YouTube / widescreen", 1920, 1080),
    ("9:16", "9:16", "Shorts / Reels", 1080, 1920),
    ("1:1", "1:1", "Square / feed", 1080, 1080),
    ("4:3", "4:3", "Classic", 1440, 1080),
]

# (key, label, description)
MODE_PRESETS: List[Tuple[str, str, str]] = [
    ("auto_recap", "Auto Recap",
     "Import a chapter or episode; script, voice and captions are built for you."),
    ("shorts", "Shorts",
     "Vertical 9:16 highlights with burned-in captions."),
    ("manual", "Manual Edit",
     "Skip the pipeline and cut on the timeline yourself."),
]


def aspect_preset(aspect: str) -> Optional[Tuple[str, str, str, int, int]]:
    for preset in ASPECT_PRESETS:
        if preset[0] == aspect:
            return preset
    return None


def apply_aspect_mode(settings: Dict, aspect: str, mode: str) -> Dict:
    """Write aspect + workflow mode into project settings (in place)."""
    preset = aspect_preset(aspect)
    if preset is not None:
        _aspect, _label, _use, width, height = preset
        settings["aspect_ratio"] = preset[0]
        settings["width"] = width
        settings["height"] = height
        settings["resolution"] = f"{width}x{height}"
    if mode in {key for key, _label, _desc in MODE_PRESETS}:
        settings["workflow_mode"] = mode
    return settings


# ---------------------------------------------------------------- mismatch
def media_mismatch(project_w: int, project_h: int,
                   media_w: int, media_h: int) -> bool:
    """True when dropped media differs in aspect (>2%) or resolution."""
    if not project_w or not project_h or not media_w or not media_h:
        return False
    if (media_w, media_h) == (project_w, project_h):
        return False
    project_ratio = project_w / project_h
    media_ratio = media_w / media_h
    if abs(media_ratio - project_ratio) / project_ratio > 0.02:
        return True
    return True  # same aspect, different resolution still counts


def mismatch_decision(project_w: int, project_h: int,
                      media_w: int, media_h: int,
                      remembered: str = "ask") -> str:
    """Return 'none' | 'keep' | 'match' | 'prompt'."""
    if not media_mismatch(project_w, project_h, media_w, media_h):
        return "none"
    if remembered in ("keep", "match"):
        return remembered
    return "prompt"


def match_project_to_media(settings: Dict, media_w: int, media_h: int,
                           media_fps: float = 0.0) -> Dict:
    """Adopt the media resolution (even dimensions for H.264) as project."""
    width = max(2, int(media_w) // 2 * 2)
    height = max(2, int(media_h) // 2 * 2)
    settings["width"] = width
    settings["height"] = height
    settings["resolution"] = f"{width}x{height}"
    # Keep a named aspect when the media matches a preset ratio.
    ratio = width / height
    settings["aspect_ratio"] = next(
        (preset[0] for preset in ASPECT_PRESETS
         if abs(preset[3] / preset[4] - ratio) / ratio <= 0.02),
        f"{width}:{height}")
    if media_fps and 1 <= media_fps <= 120:
        settings["fps"] = int(round(media_fps))
    return settings


# ------------------------------------------------------------------ relink
def project_missing_files(project) -> List[str]:
    """Missing source files across source list, segments and timeline."""
    found: List[str] = []
    seen = set()

    def add(path):
        if path and path not in seen:
            seen.add(path)
            if not os.path.exists(path):
                found.append(path)

    for path in getattr(project, "source_files", []) or []:
        add(path)
    for segment in getattr(project, "segments", []) or []:
        visual = getattr(segment, "visual", None)
        add(getattr(visual, "file", None))
        add(getattr(segment, "source_path", None))
        audio = getattr(segment, "audio", None)
        add(getattr(audio, "file", None))
    settings = getattr(project, "settings", {}) or {}
    sequences = settings.get("sequences")
    timelines = []
    if isinstance(sequences, dict):
        for data in sequences.values():
            if isinstance(data, dict) and isinstance(
                    data.get("timeline"), dict):
                timelines.append(data["timeline"])
    if isinstance(settings.get("timeline"), dict):
        timelines.append(settings["timeline"])
    for timeline_data in timelines:
        for clip in timeline_data.get("clips", []) or []:
            if not isinstance(clip, dict):
                continue
            if clip.get("role") == "adjustment":
                continue
            add(clip.get("source_path"))
            add(clip.get("linked_audio"))
            for angle in clip.get("angles", []) or []:
                add(angle)
    return found


def apply_project_relink(project, mapping: Dict[str, str]) -> int:
    """Rewrite every reference in ``mapping``; returns references changed."""
    if not mapping:
        return 0
    changed = 0
    sources = getattr(project, "source_files", []) or []
    for index, path in enumerate(sources):
        if path in mapping:
            sources[index] = mapping[path]
            changed += 1
    for segment in getattr(project, "segments", []) or []:
        visual = getattr(segment, "visual", None)
        if visual is not None and visual.file in mapping:
            visual.file = mapping[visual.file]
            changed += 1
        if getattr(segment, "source_path", None) in mapping:
            segment.source_path = mapping[segment.source_path]
            changed += 1
        audio = getattr(segment, "audio", None)
        if audio is not None and audio.file in mapping:
            audio.file = mapping[audio.file]
            changed += 1
    settings = getattr(project, "settings", {}) or {}
    timelines = []
    sequences = settings.get("sequences")
    if isinstance(sequences, dict):
        for data in sequences.values():
            if isinstance(data, dict) and isinstance(
                    data.get("timeline"), dict):
                timelines.append(data["timeline"])
    if isinstance(settings.get("timeline"), dict):
        timelines.append(settings["timeline"])
    for timeline_data in timelines:
        for clip in timeline_data.get("clips", []) or []:
            if not isinstance(clip, dict):
                continue
            for key in ("source_path", "linked_audio"):
                if clip.get(key) in mapping:
                    clip[key] = mapping[clip[key]]
                    changed += 1
            angles = clip.get("angles") or []
            clip["angles"] = [mapping.get(path, path) for path in angles]
    return changed


# ------------------------------------------------------------ adjustment
# Color keys an adjustment layer may carry (the M2 inspector Color set).
ADJUSTMENT_COLOR_KEYS = (
    "brightness", "contrast", "saturation", "temperature", "tint",
    "exposure", "highlights", "shadows", "vibrance", "hue",
    "hsl_saturation", "gamma", "vignette", "lut_path", "color_enabled",
    "color_curves",
)


def make_adjustment_clip(start: float, duration: float,
                         track: int = 1) -> TimelineClip:
    """An adjustment layer: no source media, grade params in effects.

    Starts with a mild visible grade so adding one is obviously real;
    the inspector Color tab edits the same effects dict.
    """
    return TimelineClip(
        source_path="", start=max(0.0, float(start)),
        duration=max(0.1, float(duration)), track=int(track),
        name="Adjustment Layer", media_type="adjustment",
        role="adjustment",
        effects={"saturation": 1.15, "contrast": 1.05,
                 "color_enabled": 1.0})


def adjustment_grade_chain(clip, width: int, height: int,
                           start: float, end: float) -> str:
    """ffmpeg grade filters for an adjustment clip, time-gated.

    Reuses the exact per-clip grade chain (_effect_filters) restricted to
    color keys, with an enable window on every filter so the grade only
    applies inside the layer's range.
    """
    from core.project import Segment
    from core.render.long_video import _effect_filters

    effects = {key: value for key, value in (clip.effects or {}).items()
               if key in ADJUSTMENT_COLOR_KEYS}
    chain = _effect_filters(
        Segment(id=0, analysis_data={"effects": effects}),
        max(0.1, end - start), width, height)
    if not chain:
        return ""
    window = f":enable='between(t,{start:.3f},{end:.3f})'"
    # Split on unescaped commas only (lut3d paths escape theirs).
    parts = [item + window for item in
             re.split(r"(?<!\\),", chain.lstrip(",")) if item]
    return ",".join(parts)


# -------------------------------------------------------------- compound
def make_compound(clips: List[TimelineClip], name: str,
                  sequence_id: str) -> Tuple[Dict, TimelineClip]:
    """Group clips into a child timeline + one compound clip.

    Child clips keep their tracks and are rebased to start at 0, so
    flatten_sequences (render) and expand_compound reproduce the edit.
    The compound clip sits on the lowest video/overlay track in the
    selection (or the lowest track overall).
    """
    if not clips:
        raise ValueError("Select at least one clip to compound.")
    start = min(clip.start for clip in clips)
    end = max(clip.end for clip in clips)
    child = Timeline(name=name)
    for clip in sorted(clips, key=lambda c: (c.track, c.start)):
        clone = TimelineClip.from_dict(copy.deepcopy(clip.to_dict()))
        clone.start = clip.start - start
        child.clips.append(clone)
    video_tracks = [c.track for c in clips if c.role in ("video", "adjustment")]
    track = min(video_tracks) if video_tracks else min(
        c.track for c in clips)
    first_visual = next(
        (c.source_path for c in clips if c.source_path), "")
    compound = TimelineClip(
        source_path=first_visual, start=start, duration=end - start,
        track=track, name=name, media_type="sequence", role="video",
        sequence_id=sequence_id)
    return child.to_dict(), compound


def expand_compound(clip: TimelineClip, child_data: Dict) -> List[TimelineClip]:
    """Inverse of make_compound, honoring the compound's trim window."""
    child = Timeline.from_dict(copy.deepcopy(child_data))
    visible_start = clip.in_point
    visible_end = clip.in_point + clip.duration
    expanded = []
    for nested in child.clips:
        start = max(nested.start, visible_start)
        end = min(nested.end, visible_end)
        if end <= start:
            continue
        clone = TimelineClip.from_dict(copy.deepcopy(nested.to_dict()))
        clone.start = clip.start + (start - visible_start)
        clone.duration = end - start
        clone.in_point = nested.in_point + (start - nested.start)
        expanded.append(clone)
    return expanded
