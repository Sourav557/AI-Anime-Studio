"""Auto Edit orchestrator: editing-skills library applied to a timeline.

Deterministic and offline by default. The pass analyzes story beats, then
applies the playbooks in ``core.agent.editing_skills`` stage by stage,
recording every change as an :class:`EditOp` that cites the skill behind
it. The resulting :class:`EditPlan` is JSON-safe and reproducible: same
input timeline and project produce the same plan dict (no randomness, no
clock, no fresh clip ids in the plan).

The input timeline is never mutated; work happens on a deepcopy, so the
caller can undo by keeping the original snapshot. When a project is
given, ``project.settings`` gains ``music_bed`` (if a bed was selected)
and, from :func:`apply_auto_edit`, ``auto_edit`` = the plan dict, which
the comic render path can read for per-boundary transitions.
"""
from __future__ import annotations

import copy
import json
import os
import re
import textwrap
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from core.agent import autopilot
from core.agent.editing_skills import SKILL_PARAMETERS
from core.agent.editing_skills.grammar import (
    TRANSITION_DURATIONS,
    choose_transition,
)
from core.editor.model import Timeline, TimelineClip

_PARAMS = SKILL_PARAMETERS

_REVEAL_WORDS = (
    "reveal", "secret", "truth", "suddenly", "turns out", "discovered",
    "hidden identity", "betray", "twist", "awakens", "awakened",
    "transformation", "real power", "actually",
)
_ESCALATION_WORDS = (
    "fight", "battle", "attack", "chase", "explosion", "danger", "enemy",
    "war", "strike", "ambush", "threat", "surges", "clash", "trap",
    "hunt", "escape",
)
_SCENE_CHANGE_WORDS = (
    "meanwhile", "elsewhere", "later", "next day", "years later",
    "back at", "across the", "far away", "that night", "by morning",
)
_EMOTION_WORDS = (
    "tears", "cry", "cries", "remember", "promise", "heart", "love",
    "mother", "father", "friend", "goodbye", "smile", "grief", "misses",
)
_CLIFFHANGER_WORDS = (
    "what happens", "next episode", "to be continued", "cliffhanger",
    "find out", "will he", "will she", "will they",
)

# Rotation pool used only if a chosen style would repeat the previous
# boundary's non-cut style.
_ROTATION = ("dissolve", "wipeleft", "slideleft", "zoomin", "whip", "flash")


@dataclass
class EditOp:
    """One recorded edit decision, citing the skill that motivated it."""

    skill: str
    action: str
    target: object  # clip name (str) or boundary index (int)
    reason: str
    params: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "skill": self.skill,
            "action": self.action,
            "target": self.target,
            "reason": self.reason,
            "params": dict(self.params),
        }


@dataclass
class EditPlan:
    ops: List[EditOp] = field(default_factory=list)
    transitions: List[dict] = field(default_factory=list)
    score_before: float = 0.0
    score_after: float = 0.0
    beats: List[dict] = field(default_factory=list)

    def grouped(self) -> Dict[str, List[EditOp]]:
        groups: Dict[str, List[EditOp]] = {}
        for op in self.ops:
            groups.setdefault(op.skill, []).append(op)
        return groups

    def summary(self) -> str:
        groups = self.grouped()
        styles = [item["style"] for item in self.transitions]
        lines = [
            f"Auto edit: {len(self.ops)} ops across {len(groups)} skills; "
            f"score {self.score_before:.1f} -> {self.score_after:.1f}.",
            "Skills: " + ", ".join(
                f"{skill} x{len(ops)}" for skill, ops in groups.items()),
        ]
        if styles:
            lines.append("Transitions: " + " -> ".join(styles))
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "ops": [op.to_dict() for op in self.ops],
            "transitions": [dict(item) for item in self.transitions],
            "beats": [dict(beat) for beat in self.beats],
            "score_before": self.score_before,
            "score_after": self.score_after,
            "summary": self.summary(),
        }


# --------------------------------------------------------------------------
# Beat analysis
# --------------------------------------------------------------------------

def _videos(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "video" and clip.track == 0),
        key=lambda clip: (clip.start, clip.id))


def _voices(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "audio" and clip.audio_bus in ("dialogue", "voice")),
        key=lambda clip: (clip.start, clip.id))


def _has(text: str, words) -> bool:
    return any(word in text for word in words)


def _normalize_hook_score(raw) -> float:
    try:
        value = float(raw or 0.0)
    except (TypeError, ValueError):
        return 0.0
    if value > 1.0:  # some ingest paths store 0-10
        value /= 10.0
    return round(max(0.0, min(1.0, value)), 3)


def _classify(index: int, total: int, text: str, hook_score: float) -> str:
    lower = text.lower()
    if index == 0:
        return "hook"
    if index == total - 1 and total >= 2:
        return "cliffhanger"
    if _has(lower, _REVEAL_WORDS):
        return "reveal"
    if _has(lower, _SCENE_CHANGE_WORDS):
        return "scene_change"
    if _has(lower, _ESCALATION_WORDS):
        return "escalation"
    if hook_score >= 0.75:
        return "escalation"
    if index == 1 or _has(lower, _EMOTION_WORDS):
        return "setup"
    return "same_scene"


def analyze_timeline(timeline: Timeline, project=None) -> List[dict]:
    """Classify each story clip into a beat.

    Uses position, narration/caption text keywords, clip name, and
    ``hook_score`` from the linked segment when present. A leading
    "Cold open" teaser is excluded; beats align with the story clips.
    """
    videos = [clip for clip in _videos(timeline)
              if clip.name != "Cold open"]
    segments = list(getattr(project, "segments", []) or [])
    captions = [clip for clip in timeline.clips
                if clip.role == "caption" and clip.text
                and not (clip.effects or {}).get("title_style")]
    beats: List[dict] = []
    total = len(videos)
    for index, clip in enumerate(videos):
        segment = clip.original_segment
        if segment is None and index < len(segments):
            segment = segments[index]
        narration = (getattr(segment, "narration", "") or "").strip()
        if not narration:
            overlapping = [
                cap.text.strip() for cap in captions
                if cap.start < clip.end and clip.start < cap.end]
            narration = " ".join(overlapping).strip()
        if not narration:
            narration = (clip.text or "").strip()
        hook_score = _normalize_hook_score(
            getattr(segment, "hook_score", None)
            if segment is not None
            else (clip.asset_params or {}).get("hook_score"))
        searchable = f"{clip.name} {narration}"
        lower = searchable.lower()
        beats.append({
            "index": index,
            "clip_id": clip.id,
            "name": clip.name,
            "beat": _classify(index, total, searchable, hook_score),
            "start": round(clip.start, 3),
            "duration": round(clip.duration, 3),
            "narration": narration[:240],
            "hook_score": hook_score,
            "emotion": _has(lower, _EMOTION_WORDS),
            "action": _has(lower, _ESCALATION_WORDS),
            "question": "?" in narration
            or _has(lower, _CLIFFHANGER_WORDS),
        })
    return beats


# --------------------------------------------------------------------------
# Orchestrator
# --------------------------------------------------------------------------

def _title_text(narration: str, fallback: str) -> str:
    words = re.findall(r"[A-Za-z0-9']+", narration or "")
    if len(words) >= 3:
        # Complete phrase only: never end a title on a dangling word
        # ("HERO STANDS STILL LOOKING AROUND THE").
        dangling = {"the", "a", "an", "and", "but", "to", "of", "in",
                    "on", "is", "are", "was", "with", "as", "that"}
        picked = words[:6]
        while len(picked) > 3 and picked[-1].lower() in dangling:
            picked.pop()
        text = " ".join(picked).upper()
        while len(text) > 42 and len(picked) > 3:
            picked.pop()
            text = " ".join(picked).upper()
        return text
    return fallback


def _probe_duration(path: str, fallback: float) -> float:
    try:
        from core.ffmpeg_utils import probe
        duration = float(probe(path).get("duration", 0.0) or 0.0)
        return duration if duration > 0 else fallback
    except Exception:
        return fallback


def _orchestrate(timeline, project, progress, cancel_event):
    def stage(name: str) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("auto edit cancelled")
        if progress is not None:
            progress(name)

    working = copy.deepcopy(timeline)
    score_before = autopilot.quality_score(timeline)
    ops: List[EditOp] = []
    transitions: List[dict] = []

    stage("analyze")
    beats = analyze_timeline(working, project)
    story = [clip for clip in _videos(working)
             if clip.name != "Cold open"]
    if not story:
        plan = EditPlan(ops, transitions, score_before, score_before, beats)
        return plan, working

    # -- Hook: cold open teaser first ------------------------------------
    stage("hook")
    if len(story) >= 2 and autopilot.add_cold_open(working):
        ops.append(EditOp(
            "hook", "add_cold_open", "Cold open",
            "Tease a later high-energy panel for ~1.25s before the story "
            "starts so the first seconds earn attention.",
            {"duration_s": _PARAMS["hook"]["cold_open_s"]}))
    story = [clip for clip in _videos(working)
             if clip.name != "Cold open"]

    # Pair body captions to story clips before pacing moves anything.
    caption_pairs = []
    for cap in working.clips:
        if cap.role != "caption" or (cap.effects or {}).get("title_style"):
            continue
        best, best_overlap = None, 0.0
        for index, clip in enumerate(story):
            overlap = min(cap.end, clip.end) - max(cap.start, clip.start)
            if overlap > best_overlap:
                best, best_overlap = index, overlap
        if best is not None:
            caption_pairs.append((cap, best, story[best].start))

    # -- Pacing: 2-5s varied by beat, narration floor wins ---------------
    stage("pacing")
    voices = _voices(working)
    targets = _PARAMS["pacing"]["targets_s"]
    variation = _PARAMS["pacing"]["variation_cycle_s"]
    shot_min = _PARAMS["pacing"]["shot_min_s"]
    shot_max = _PARAMS["pacing"]["shot_max_s"]
    for index, clip in enumerate(story):
        beat = beats[index]["beat"]
        desired = targets.get(beat, 3.0) + variation[index % len(variation)]
        desired = max(shot_min, min(shot_max, desired))
        if index < len(voices):
            floor = voices[index].duration + _PARAMS["audio"]["l_cut_tail_s"]
            if floor > desired:
                desired = floor  # never cut speech to hit the bound
        if clip.duration < shot_min and clip.media_type != "image" \
                and clip.source_duration is not None \
                and clip.source_duration - clip.in_point < shot_min:
            continue  # not enough source to extend honestly
        if abs(desired - clip.duration) > 0.02:
            ops.append(EditOp(
                "rhythm", "shape_pacing", clip.name or index,
                f"{beat} beat shot shaped to {desired:.2f}s "
                f"(bounds {shot_min:.0f}-{shot_max:.0f}s, varied by beat).",
                {"beat": beat, "from_s": round(clip.duration, 3),
                 "to_s": round(desired, 3)}))
            clip.duration = desired
    moved = autopilot.close_gaps(working)
    if moved:
        ops.append(EditOp(
            "continuity", "close_gaps", "timeline",
            "Closed dead-air gaps so picture is contiguous.",
            {"clips_moved": moved}))

    # -- Narration J/L attach + caption realign ---------------------------
    stage("narration")
    fixed = autopilot.attach_narration(working)
    autopilot.close_gaps(working)
    fixed += autopilot.attach_narration(working)
    if voices:
        ops.append(EditOp(
            "jl_cuts", "attach_narration", "timeline",
            "Narration leads picture by 0.10s (J-cut) with a 0.12s tail "
            "(L-cut); no silence holes between lines.",
            {"adjustments": fixed,
             "j_cut_lead_s": _PARAMS["audio"]["j_cut_lead_s"]}))
    realigned = 0
    for cap, index, old_video_start in caption_pairs:
        clip = story[index]
        new_start = cap.start + (clip.start - old_video_start)
        new_start = max(clip.start, min(new_start, clip.end - 0.3))
        if abs(new_start - cap.start) > 0.02:
            cap.start = new_start
            realigned += 1
        cap.duration = max(0.3, min(cap.duration, clip.end - cap.start))
    if realigned:
        ops.append(EditOp(
            "captions", "realign_captions", "timeline",
            "Captions moved with their shots after pacing.",
            {"captions_moved": realigned}))

    # -- Motion + color ----------------------------------------------------
    stage("motion_color")
    motion = _PARAMS["motion"]
    color = _PARAMS["color"]

    def apply_motion(clip, kind, skill, reason, params):
        duration = max(0.1, clip.duration)
        if kind == "punch_in":
            clip.scale_keyframes = [
                {"time": 0.0, "value": motion["punch_in_from"]},
                {"time": duration, "value": motion["punch_in_to"]}]
            clip.position_keyframes = [
                {"time": 0.0, "x": 0.0, "y": 0.0},
                {"time": duration, "x": 0.0, "y": 0.0}]
        elif kind == "slow_push":
            clip.scale_keyframes = [
                {"time": 0.0, "value": 1.0},
                {"time": duration, "value": motion["slow_push_to"]}]
            clip.position_keyframes = [
                {"time": 0.0, "x": 0.0, "y": 0.0},
                {"time": duration, "x": 0.0, "y": 0.0}]
        elif kind == "pan":
            direction = 1 if params["index"] % 2 == 0 else -1
            clip.scale_keyframes = [
                {"time": 0.0, "value": motion["pan_base_scale"]},
                {"time": duration, "value": motion["pan_base_scale"]}]
            clip.position_keyframes = [
                {"time": 0.0, "x": -motion["pan_px"] * direction, "y": 0.0},
                {"time": duration, "x": motion["pan_px"] * direction,
                 "y": 0.0}]
        else:  # ken_burns alternate in/out
            zoom_in = params["index"] % 2 == 0
            start_scale = 1.0 if zoom_in else motion["slow_push_to"]
            end_scale = motion["slow_push_to"] if zoom_in else 1.0
            direction = 1 if zoom_in else -1
            clip.scale_keyframes = [
                {"time": 0.0, "value": start_scale},
                {"time": duration, "value": end_scale}]
            clip.position_keyframes = [
                {"time": 0.0, "x": -motion["drift_px"] * direction,
                 "y": 0.0},
                {"time": duration, "x": motion["drift_px"] * direction,
                 "y": 4.0}]
        ops.append(EditOp(skill, "panel_motion", clip.name or params["index"],
                          reason, dict(params, kind=kind)))

    for clip in _videos(working):
        if clip.name == "Cold open":
            apply_motion(
                clip, "punch_in", "punch_in",
                "Cold open punches in 1.00 -> 1.12 to grab attention.",
                {"index": 0, "scale_from": motion["punch_in_from"],
                 "scale_to": motion["punch_in_to"]})
    for index, clip in enumerate(story):
        beat = beats[index]
        if beat["beat"] in ("reveal", "cliffhanger"):
            apply_motion(
                clip, "punch_in", "punch_in",
                f"{beat['beat']} beat punches in 1.00 -> 1.12; the push "
                "says this moment matters.",
                {"index": index, "beat": beat["beat"],
                 "scale_from": motion["punch_in_from"],
                 "scale_to": motion["punch_in_to"]})
        elif beat["action"] or beat["beat"] == "escalation":
            apply_motion(
                clip, "pan", "motion",
                "Action beat pans across the panel over a 1.08 base scale.",
                {"index": index, "beat": beat["beat"],
                 "pan_px": motion["pan_px"]})
        elif beat["emotion"]:
            apply_motion(
                clip, "slow_push", "motion",
                "Emotion beat gets a slow 1.00 -> 1.05 push, no pan.",
                {"index": index, "beat": beat["beat"],
                 "scale_to": motion["slow_push_to"]})
        else:
            apply_motion(
                clip, "ken_burns", "motion",
                "Still panel animated with alternating Ken Burns drift so "
                "consecutive shots never move identically.",
                {"index": index, "beat": beat["beat"]})
        # Color pop: raise only, never flatten a deliberate grade.
        strong = beat["beat"] in ("reveal", "cliffhanger")
        want_contrast = color["reveal_contrast"] if strong \
            else color["contrast"]
        want_saturation = color["reveal_saturation"] if strong \
            else color["saturation"]

        def graded(key, want, clip=clip):
            raw = clip.effects.get(key)
            if raw is None:
                return want
            value = float(raw)
            if value < 0.5:  # legacy delta-style grade
                value = 1.0 + value
            return max(value, want)

        clip.effects["contrast"] = graded("contrast", want_contrast)
        clip.effects["saturation"] = graded("saturation", want_saturation)
        clip.effects["brightness"] = max(
            float(clip.effects.get("brightness", 0.0)), color["brightness"])
        ops.append(EditOp(
            "color_pop", "color_grade", clip.name or index,
            f"Panel grade popped to contrast "
            f"{clip.effects['contrast']:.2f} / saturation "
            f"{clip.effects['saturation']:.2f}"
            + (" (stronger for the reveal/cliffhanger)." if strong else "."),
            {"beat": beat["beat"],
             "contrast": round(clip.effects["contrast"], 3),
             "saturation": round(clip.effects["saturation"], 3)}))

    # -- Captions: ensure, safe area, 42-char wrap; then hook title -------
    stage("captions")
    has_body_captions = any(
        clip.role == "caption" and clip.text
        and not (clip.effects or {}).get("title_style")
        for clip in working.clips)
    has_cold_open = any(clip.name == "Cold open" for clip in working.clips)
    added = 0
    if not has_body_captions:
        if not has_cold_open:
            added = autopilot.add_captions(working, project)
        if not added:
            max_chars = _PARAMS["captions"]["max_chars"]
            for index, clip in enumerate(story):
                text = beats[index]["narration"].strip()
                if not text:
                    continue
                chunks = []
                for sentence in re.split(r"(?<=[.!?])\s+", text):
                    chunks.extend(textwrap.wrap(
                        sentence, width=max_chars, break_long_words=False,
                        break_on_hyphens=False) or [])
                if not chunks:
                    chunks = [text[:max_chars]]
                span = max(0.8, clip.duration / len(chunks))
                for number, chunk in enumerate(chunks):
                    start = clip.start + number * span
                    working.add(TimelineClip(
                        source_path="", start=start,
                        duration=max(0.55, min(span, clip.end - start)),
                        track=3, name="Auto caption", media_type="caption",
                        role="caption", text=chunk,
                        effects={"caption_safe_area": True}))
                    added += 1
        if added:
            ops.append(EditOp(
                "captions", "add_captions", "timeline",
                "Narration captions added in the safe area, max 42 chars "
                "per line, timed across their shots.",
                {"captions_added": added,
                 "max_chars": _PARAMS["captions"]["max_chars"]}))
    # Safe area + wrap over-long existing captions by splitting in place.
    max_chars = _PARAMS["captions"]["max_chars"]
    safe_fixed = split_count = 0
    for cap in list(working.clips):
        if cap.role != "caption":
            continue
        if not cap.effects.get("caption_safe_area"):
            cap.effects["caption_safe_area"] = True
            safe_fixed += 1
        if (cap.effects or {}).get("title_style"):
            continue
        if len(cap.text or "") > max_chars:
            chunks = textwrap.wrap(
                cap.text, width=max_chars, break_long_words=False,
                break_on_hyphens=False)
            if len(chunks) > 1:
                span = cap.duration / len(chunks)
                cap.text = chunks[0]
                cap.duration = span
                for number, chunk in enumerate(chunks[1:], 1):
                    working.add(TimelineClip(
                        source_path="", start=cap.start + number * span,
                        duration=span, track=cap.track,
                        name=cap.name or "Auto caption",
                        media_type="caption", role="caption", text=chunk,
                        effects={"caption_safe_area": True}))
                split_count += 1
    if safe_fixed or split_count:
        ops.append(EditOp(
            "captions", "caption_safe_area", "timeline",
            "Captions kept inside the safe area and wrapped to 42 chars.",
            {"safe_area_fixed": safe_fixed, "split": split_count}))
    hook_text = _title_text(beats[0]["narration"], "THE STORY BEGINS NOW")
    if autopilot.add_hook_title(working, hook_text):
        ops.append(EditOp(
            "hook", "add_hook_title", "Auto hook",
            "Hook title derived from the opening narration, on screen "
            "within 0.25s inside the safe area.",
            {"text": hook_text}))

    # -- Transitions grammar ------------------------------------------------
    stage("transitions")
    all_videos = _videos(working)
    story_index = {id(clip): index for index, clip in enumerate(story)}
    previous = ""
    for position in range(1, len(all_videos)):
        incoming = all_videos[position]
        index = story_index.get(id(incoming), position)
        beat = beats[index]["beat"] if index < len(beats) else "setup"
        style, duration, reason = choose_transition({
            "beat": beat,
            "index": position - 1,  # 0-based boundary index
            "total": len(all_videos),
            "previous": previous,
            "narration": beats[index]["narration"]
            if index < len(beats) else "",
        })
        if previous and style == previous and style != "cut":
            if beat == "cliffhanger":
                style = "dipblack" if previous == "fadeblack" else "fadeblack"
            else:
                style = next(item for item in _ROTATION if item != previous)
            duration = TRANSITION_DURATIONS[style]
            reason += "; rotated to avoid repeating the previous join"
        incoming.transition = duration
        incoming.transition_style = style
        boundary = position - 1
        transitions.append({
            "boundary": boundary,
            "style": style,
            "duration": duration,
            "skill": "transition_grammar",
            "reason": reason,
            "beat": beat,
        })
        ops.append(EditOp(
            "transition_grammar", "set_transition", boundary,
            f"{beat} boundary joins with {style} ({duration:.2f}s): "
            f"{reason}.",
            {"style": style, "duration_s": duration, "beat": beat}))
        previous = style

    # -- Music bed + SFX hits ----------------------------------------------
    stage("audio")
    duck_level = _PARAMS["audio"]["duck_level"]
    music_clips = [clip for clip in working.clips
                   if clip.role == "audio" and clip.audio_bus == "music"]
    if music_clips:
        for clip in music_clips:
            clip.duck = True
            clip.duck_level = duck_level
        ops.append(EditOp(
            "music", "duck_music", "Music bed",
            "Existing music bed ducked -12 dB under narration "
            "(duck_level 0.25).",
            {"duck_level": duck_level,
             "duck_db": _PARAMS["audio"]["duck_db"]}))
    else:
        path = ""
        configured = (getattr(project, "settings", {}) or {}).get("music_bed")
        if isinstance(configured, dict):
            path = str(configured.get("path", ""))
        elif configured:
            path = str(configured)
        if not path or not os.path.exists(path):
            path = ""
            try:
                from core.agent.asset_library import choose_music
                mood = "dramatic" if any(
                    beat["beat"] in ("escalation", "reveal")
                    for beat in beats) else "calm"
                asset = choose_music(mood)
                if asset is not None:
                    path = asset.path
            except Exception:
                path = ""
        if path and os.path.exists(path):
            volume = _PARAMS["audio"]["music_volume"]
            source_duration = _probe_duration(path, working.duration)
            working.add(TimelineClip(
                source_path=path, start=0.0,
                duration=min(working.duration, source_duration)
                if source_duration > 0 else working.duration,
                track=2, media_type="audio", role="audio",
                name="Music bed", audio_bus="music", volume=volume,
                duck=True, duck_level=duck_level))
            if project is not None:
                project.settings["music_bed"] = {
                    "path": path, "volume": volume}
            ops.append(EditOp(
                "music", "add_music_bed", "Music bed",
                "Music bed under the whole recap, ducked -12 dB under "
                "narration (duck_level 0.25).",
                {"file": os.path.basename(path), "volume": volume,
                 "duck_level": duck_level,
                 "duck_db": _PARAMS["audio"]["duck_db"]}))
        else:
            ops.append(EditOp(
                "music", "skip_music_bed", "Music bed",
                "No configured or bundled music asset found; bed skipped.",
                {}))
    # SFX hits on reveal / cliffhanger boundaries.
    try:
        from core.agent.asset_library import scan_sfx
        sfx_assets = [asset.path for asset in scan_sfx()]
    except Exception:
        sfx_assets = []
    for item in transitions:
        if item["beat"] not in ("reveal", "cliffhanger"):
            continue
        folder = "cinematic-hits" if item["beat"] == "reveal" else "impacts"
        files = sorted(path for path in sfx_assets
                       if f"{os.sep}{folder}{os.sep}" in path)
        if not files:
            continue
        incoming = all_videos[item["boundary"] + 1]
        if any(clip.role == "audio" and clip.audio_bus == "effects"
               and abs(clip.start - incoming.start) < 0.05
               for clip in working.clips):
            continue
        path = files[item["boundary"] % len(files)]
        duration = _probe_duration(path, 0.8)
        duration = min(_PARAMS["audio"]["sfx_max_s"],
                       max(0.2, duration))
        working.add(TimelineClip(
            source_path=path, start=incoming.start, duration=duration,
            track=2, media_type="audio", role="audio", name="SFX hit",
            audio_bus="effects", volume=_PARAMS["audio"]["sfx_volume"],
            asset_params={"skill": "sound_design", "beat": item["beat"]}))
        ops.append(EditOp(
            "sound_design", "add_sfx_hit", item["boundary"],
            f"Impact hit on the {item['beat']} boundary frame, rotated "
            "through the local hit library.",
            {"file": os.path.basename(path), "beat": item["beat"],
             "at_s": round(incoming.start, 3),
             "volume": _PARAMS["audio"]["sfx_volume"]}))

    # -- Retention re-hooks + cliffhanger ending ----------------------------
    stage("retention")
    interval = _PARAMS["retention"]["rehook_interval_s"]
    hold = _PARAMS["retention"]["rehook_hold_s"]
    total_duration = working.duration
    moment = interval
    while moment < total_duration - _PARAMS["retention"][
            "rehook_min_gap_from_end_s"]:
        if not any(clip.name == "Auto rehook"
                   and abs(clip.start - moment) < 1.0
                   for clip in working.clips):
            beat = next(
                (beats[index] for index, clip in enumerate(story)
                 if clip.start <= moment < clip.end),
                beats[-1])
            text = _title_text(beat["narration"], "BUT WAIT, THERE IS MORE")
            working.add(TimelineClip(
                source_path="", start=moment, duration=hold, track=3,
                name="Auto rehook", media_type="caption", role="caption",
                text=text,
                effects={"caption_safe_area": True, "title_style": {
                    "font_size": 48, "position": "bottom",
                    "color": "#FFFFFF"}}))
            ops.append(EditOp(
                "retention_rehook", "add_rehook_title", "Auto rehook",
                f"Re-hook at {moment:.0f}s restates the stakes so "
                "attention resets every ~30s.",
                {"at_s": round(moment, 3), "text": text}))
        moment += interval
    last = story[-1]
    if beats[-1]["question"] and not any(
            clip.name == "Auto cliffhanger" for clip in working.clips):
        ending_hold = _PARAMS["captions"]["ending_title_hold_s"]
        working.add(TimelineClip(
            source_path="", start=max(last.start, last.end - ending_hold),
            duration=ending_hold, track=3, name="Auto cliffhanger",
            media_type="caption", role="caption",
            text="WHAT HAPPENS NEXT?",
            effects={"caption_safe_area": True, "title_style": {
                "font_size": 48, "position": "bottom",
                "color": "#FFFFFF"}}))
        ops.append(EditOp(
            "cliffhanger", "add_ending_title", "Auto cliffhanger",
            "Final narration asks a question; ending title holds it "
            "over the last frames before black.",
            {"text": "WHAT HAPPENS NEXT?"}))
    else:
        ops.append(EditOp(
            "cliffhanger", "frame_ending", last.name or len(story) - 1,
            "Final beat held as the cliffhanger with a fadeblack join; "
            "no ending title because the last line asks no question.",
            {"hold_s": round(last.duration, 3)}))

    # -- Finish --------------------------------------------------------------
    stage("finish")
    if project is not None:
        project.settings.setdefault("frame_fill", "blur")
        project.settings.setdefault("normalize_loudness", True)
        project.settings.setdefault("duck_music", True)
    try:
        from core.agent.quality import normalize_timeline
        notes = normalize_timeline(working, project)
    except Exception:
        notes = []
    if notes:
        ops.append(EditOp(
            "finishing", "normalize_timeline", "timeline",
            "Caption collisions repaired and grades clamped to delivery "
            "limits.",
            {"fixes": len(notes)}))
    working._sort()
    score_after = autopilot.quality_score(working)
    plan = EditPlan(ops, transitions, score_before, score_after, beats)
    if progress is not None:
        progress("done")
    return plan, working


def build_auto_edit_plan(
        timeline: Timeline,
        project=None) -> Tuple[EditPlan, Timeline]:
    """Build the plan and the edited timeline; input is not mutated."""
    return _orchestrate(timeline, project, progress=None, cancel_event=None)


def apply_auto_edit(
        timeline: Timeline,
        project=None,
        progress: Optional[Callable[[str], None]] = None,
        cancel_event=None) -> Tuple[Timeline, EditPlan]:
    """Apply the orchestrator with progress/cancel between stages.

    ``progress`` receives stage names (analyze, hook, pacing, narration,
    motion_color, captions, transitions, audio, retention, finish, done).
    If ``cancel_event`` (anything with ``is_set()``) is set between
    stages, :class:`InterruptedError` is raised and no plan is written.
    On success the plan dict is stored in
    ``project.settings["auto_edit"]`` when a project is given.
    """
    plan, working = _orchestrate(timeline, project, progress, cancel_event)
    if project is not None:
        project.settings["auto_edit"] = plan.to_dict()
    return working, plan


def refine_plan_with_llm(plan: EditPlan, provider) -> EditPlan:
    """Optional LLM refinement: reorder ops / rewrite reasons only.

    The provider must expose ``complete(prompt) -> str`` returning JSON
    ``{"order": [op indices], "reasons": {"<index>": "text"}}``. The
    order must be a permutation of the existing ops; transitions, beats
    and scores are never touched. Any failure (no provider, no
    ``complete``, bad JSON, bad permutation) returns the original plan
    unchanged, so the offline path can never break.
    """
    complete = getattr(provider, "complete", None)
    if not callable(complete) or not plan.ops:
        return plan
    try:
        from core.agent.editing_skills import skill_brief
        prompt = (
            "You are refining an auto-edit plan. Reorder ops only if a "
            "different order reads better, and optionally rewrite reasons "
            "more clearly. Do not add or remove ops.\n\n"
            + skill_brief()
            + "\n\nOPS:\n"
            + json.dumps([op.to_dict() for op in plan.ops], indent=1)
            + '\n\nReply with JSON only: {"order": [indices], '
              '"reasons": {"<index>": "text"}}')
        raw = complete(prompt)
        text = str(raw).strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?|```$", "", text,
                          flags=re.MULTILINE).strip()
        payload = json.loads(text)
        order = [int(item) for item in payload["order"]]
        if sorted(order) != list(range(len(plan.ops))):
            return plan
        reasons = payload.get("reasons") or {}
        new_ops = []
        for index in order:
            op = copy.deepcopy(plan.ops[index])
            reason = reasons.get(str(index), reasons.get(index))
            if isinstance(reason, str) and reason.strip():
                op.reason = reason.strip()[:240]
            new_ops.append(op)
        return EditPlan(new_ops, copy.deepcopy(plan.transitions),
                        plan.score_before, plan.score_after,
                        copy.deepcopy(plan.beats))
    except Exception:
        return plan


__all__ = [
    "EditOp",
    "EditPlan",
    "analyze_timeline",
    "apply_auto_edit",
    "build_auto_edit_plan",
    "refine_plan_with_llm",
]
