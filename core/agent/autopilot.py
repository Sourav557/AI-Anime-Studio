"""Deterministic professional auto-edit pass for the timeline agent.

This is the fallback that runs when the user presses Auto Edit or when the
planner is unavailable. It applies safe editorial rules only: close dead gaps,
keep narration attached to its picture, add a hook title, and set restrained
transitions. It never invents media.
"""
from __future__ import annotations

import copy
from typing import List

from core.editor.model import Timeline, TimelineClip


def _video_clips(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "video" and clip.track == 0),
        key=lambda clip: (clip.start, clip.id))


def close_gaps(timeline: Timeline) -> int:
    """Ripple the video track so no dead air remains between shots."""
    clips = _video_clips(timeline)
    if len(clips) < 2:
        return 0
    moved = 0
    cursor = clips[0].start
    for clip in clips:
        if abs(clip.start - cursor) > 0.001:
            clip.start = cursor
            moved += 1
        cursor = clip.end
    timeline._sort()
    return moved


def attach_narration(timeline: Timeline) -> int:
    """Start each narration clip with its matching picture and close tails."""
    videos = _video_clips(timeline)
    voices = sorted(
        (clip for clip in timeline.clips
         if clip.role == "audio" and clip.audio_bus == "dialogue"),
        key=lambda clip: (clip.start, clip.id))
    if not videos or not voices:
        return 0
    if len(videos) == len(voices):
        pairs = zip(videos, voices)
    else:
        pairs = zip(videos[:len(voices)], voices)
    fixed = 0
    for video, voice in pairs:
        if abs(voice.start - video.start) > 0.02:
            voice.start = video.start
            fixed += 1
        if voice.end > video.end + 0.02:
            video.duration = max(video.duration, voice.duration)
            fixed += 1
        if voice.duration < video.duration - 0.02:
            video.duration = max(0.5, voice.duration + 0.12)
            fixed += 1
    timeline._sort()
    return fixed


def add_hook_title(timeline: Timeline, text: str = "THE STORY BEGINS") -> bool:
    if not timeline.clips:
        return False
    at = max(0.0, _video_clips(timeline)[0].start if _video_clips(timeline) else 0.0)
    if any(clip.role == "caption" and clip.name == "Auto hook" for clip in timeline.clips):
        return False
    timeline.add(TimelineClip(
        source_path="", start=at + 0.25, duration=2.4, track=3,
        name="Auto hook", media_type="caption", role="caption",
        text=text, effects={"title_style": {
            "font_size": 54, "position": "center", "color": "#FFFFFF"}}))
    return True


def auto_edit(timeline: Timeline, project=None, title: str = "") -> Timeline:
    """Return a safe, professional first-pass edit."""
    working = copy.deepcopy(timeline)
    close_gaps(working)
    attach_narration(working)
    add_hook_title(working, title or "THE STORY BEGINS")
    videos = _video_clips(working)
    for clip in videos[:4]:
        if clip.transition is None:
            clip.transition = 0.22
            clip.transition_style = "fade"
    if project is not None:
        project.settings.setdefault("frame_fill", "blur")
        project.settings.setdefault("normalize_loudness", True)
        project.settings.setdefault("duck_music", True)
    working._sort()
    return working
