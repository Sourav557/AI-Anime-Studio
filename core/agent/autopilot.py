"""Multi-stage professional first-pass editor.

The pass is deliberately deterministic: it is the safety net that runs even
when no LLM is available. It encodes the craft rules in ``skills.py`` rather
than pretending a language model alone is an editor.
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from typing import List, Optional

from core.editor.model import Timeline, TimelineClip


@dataclass
class AutoEditReport:
    changes: List[str] = field(default_factory=list)
    score: float = 0.0
    notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        return "; ".join(self.changes) if self.changes else "No changes"


def _video_clips(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "video" and clip.track == 0),
        key=lambda clip: (clip.start, clip.id))


def _voice_clips(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "audio" and clip.audio_bus in ("dialogue", "voice")),
        key=lambda clip: (clip.start, clip.id))


def close_gaps(timeline: Timeline) -> int:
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
    """Pair narration to picture, trim tails and add a short J-cut lead."""
    videos = _video_clips(timeline)
    voices = _voice_clips(timeline)
    if not videos or not voices:
        return 0
    pairs = list(zip(videos[:len(voices)], voices))
    fixed = 0
    for index, (video, voice) in enumerate(pairs):
        target = video.start
        if index > 0:
            target = max(0.0, target - 0.10)
        if abs(voice.start - target) > 0.02:
            voice.start = target
            fixed += 1
        if voice.end > video.end + 0.02:
            video.duration = max(video.duration, voice.duration)
            fixed += 1
        if voice.duration < video.duration - 0.02:
            video.duration = max(0.5, voice.duration + 0.12)
            fixed += 1
        voice.volume_keyframes = [
            {"time": 0.0, "value": 0.0},
            {"time": 0.08, "value": 1.0},
            {"time": max(0.1, voice.duration - 0.08), "value": 1.0},
            {"time": max(0.15, voice.duration), "value": 0.0},
        ]
    timeline._sort()
    return fixed


def shape_pacing(timeline: Timeline) -> int:
    """Short hook, breathing middle, slightly longer final beat."""
    videos = _video_clips(timeline)
    changed = 0
    for index, clip in enumerate(videos):
        if index == 0:
            desired = min(2.4, max(1.6, clip.duration))
        elif index == len(videos) - 1:
            desired = min(3.4, max(2.2, clip.duration))
        else:
            desired = min(4.4, max(2.2, clip.duration))
        if abs(desired - clip.duration) > 0.02:
            clip.duration = desired
            changed += 1
    close_gaps(timeline)
    return changed


def _visual_energy(path: str) -> float:
    try:
        import cv2
        import numpy as np

        image = cv2.imread(path)
        if image is None:
            return 0.0
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        contrast = float(gray.std())
        color = float(np.std(image.reshape(-1, 3), axis=0).mean())
        return sharp * 0.55 + contrast * 0.30 + color * 0.15
    except Exception:
        return 0.0


def add_cold_open(timeline: Timeline) -> bool:
    """Open on the strongest of the first three visuals, then enter the story."""
    videos = _video_clips(timeline)
    if len(videos) < 2:
        return False
    ranked = sorted(videos[:3], key=lambda clip: _visual_energy(clip.source_path),
                    reverse=True)
    if not ranked:
        return False
    source = ranked[0]
    teaser = TimelineClip.from_dict(source.to_dict())
    teaser.start = 0.0
    teaser.duration = 1.25
    teaser.in_point = 0.0
    teaser.name = "Cold open"
    teaser.scale = 1.08
    teaser.transition = 0.18
    teaser.transition_style = "fade"
    for clip in timeline.clips:
        clip.start += teaser.duration
    timeline.add(teaser)
    timeline._sort()
    return True


def add_hook_title(timeline: Timeline, text: str = "THE STORY BEGINS") -> bool:
    videos = _video_clips(timeline)
    if not videos:
        return False
    if any(clip.role == "caption" and clip.name == "Auto hook"
           for clip in timeline.clips):
        return False
    timeline.add(TimelineClip(
        source_path="", start=videos[0].start + 0.25, duration=2.2, track=3,
        name="Auto hook", media_type="caption", role="caption", text=text,
        effects={"caption_safe_area": True, "title_style": {
            "font_size": 48, "position": "bottom", "color": "#FFFFFF"}}))
    return True


def add_captions(timeline: Timeline, project=None) -> int:
    if any(clip.role == "caption" and (clip.name == "Auto caption" or clip.text)
           for clip in timeline.clips):
        return 0
    videos = _video_clips(timeline)
    segments = list(getattr(project, "segments", []) or [])
    added = 0
    for index, video in enumerate(videos):
        text = ""
        if index < len(segments):
            text = (segments[index].narration or "").strip()
        if not text:
            continue
        words = text.split()
        chunks = [" ".join(words[i:i + 6])
                  for i in range(0, len(words), 6)] or [text]
        span = max(0.8, video.duration / len(chunks))
        for number, chunk in enumerate(chunks):
            start = video.start + number * span
            timeline.add(TimelineClip(
                source_path="", start=start,
                duration=max(0.55, min(span, video.end - start)),
                track=3, name="Auto caption", media_type="caption",
                role="caption", text=chunk,
                effects={"caption_safe_area": True}))
            added += 1
    return added


def add_punch_ins(timeline: Timeline, limit: int = 5) -> int:
    """Split static shots into a tighter detail view for visual refresh."""
    videos = _video_clips(timeline)
    changed = 0
    for index, clip in enumerate(videos):
        if changed >= limit or clip.duration < 3.2:
            continue
        if index % 2 == 0:
            continue
        at = clip.start + clip.duration * 0.55
        right = timeline.split(clip.id, at)
        if right is None:
            continue
        right.scale = 1.08
        right.name = f"{clip.name} detail".strip()
        changed += 1
    return changed


def set_cut_style(timeline: Timeline) -> int:
    videos = _video_clips(timeline)
    changed = 0
    for index, clip in enumerate(videos):
        if index == 0:
            continue
        if clip.transition is None:
            clip.transition = 0.16 if index < 4 else 0.10
            clip.transition_style = "fade"
            changed += 1
    return changed


def quality_score(timeline: Timeline) -> float:
    videos = _video_clips(timeline)
    voices = _voice_clips(timeline)
    if not videos:
        return 0.0
    gaps = sum(
        max(0.0, videos[i + 1].start - videos[i].end)
        for i in range(len(videos) - 1))
    total = max(0.1, timeline.duration)
    score = 10.0
    score -= min(3.0, (gaps / total) * 30)
    if len(videos) > 1 and videos[0].duration > 2.6:
        score -= 0.8
    if len(voices) < max(1, len(videos) // 2):
        score -= 1.5
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    if not captions:
        score -= 1.0
    transitions = sum(1 for clip in videos if clip.transition is not None)
    score += min(0.8, transitions * 0.08)
    return round(max(0.0, min(10.0, score)), 1)


def auto_edit(timeline: Timeline, project=None, title: str = "") -> Timeline:
    working = copy.deepcopy(timeline)
    close_gaps(working)
    shape_pacing(working)
    attach_narration(working)
    close_gaps(working)
    attach_narration(working)
    add_captions(working, project)
    add_punch_ins(working)
    add_cold_open(working)
    add_hook_title(working, title or "THE STORY BEGINS")
    set_cut_style(working)
    if project is not None:
        project.settings.setdefault("frame_fill", "blur")
        project.settings.setdefault("normalize_loudness", True)
        project.settings.setdefault("duck_music", True)
    working._sort()
    return working
