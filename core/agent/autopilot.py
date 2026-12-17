"""Multi-stage professional first-pass editor.

The pass is deliberately deterministic: it is the safety net that runs even
when no LLM is available. It encodes the craft rules in ``skills.py`` rather
than pretending a language model alone is an editor.
"""
from __future__ import annotations

import copy
import os
import re
import textwrap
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
    videos = [clip for clip in _video_clips(timeline)
              if clip.name != "Cold open"]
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
        # A J-cut moves the voice earlier; extend its tail through the picture
        # so the next narration overlaps instead of leaving a 0.12s hole.
        if voice.end < video.end - 0.02:
            voice.duration = max(voice.duration, video.end - voice.start)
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
    videos = [clip for clip in _video_clips(timeline)
              if clip.name != "Cold open"]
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
    if any(clip.name == "Cold open" for clip in timeline.clips):
        return False
    videos = _video_clips(timeline)
    if len(videos) < 2:
        return False
    # Prefer a later shot as the teaser so Classic Auto Edit does not repeat
    # the exact opening image. Fall back to the opening three only if needed.
    teaser_pool = videos[1:6] or videos[:3]
    ranked = sorted(teaser_pool, key=lambda clip: _visual_energy(clip.source_path),
                    reverse=True)
    if not ranked:
        return False
    source = ranked[0]
    teaser = TimelineClip.from_dict(source.to_dict())
    teaser.start = 0.0
    teaser.duration = 1.25
    # Keep the source clip's in_point: resetting to 0 played the
    # file's black title-card head as the "hook" (Hero defect).
    teaser.in_point = float(source.in_point or 0.0)
    teaser.name = "Cold open"
    teaser.scale = 1.0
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


def add_panel_motion(timeline: Timeline) -> int:
    """Add restrained Ken Burns motion to long image panels."""
    added = 0
    for index, clip in enumerate(timeline.clips):
        if (clip.role != "video" or clip.media_type != "image"
                or clip.duration < 1.5 or clip.scale_keyframes):
            continue
        direction = -1 if index % 2 else 1
        clip.scale_keyframes = [
            {"time": 0.0, "value": 1.0},
            {"time": clip.duration, "value": 1.05},
        ]
        clip.position_keyframes = [
            {"time": 0.0, "x": -10 * direction, "y": 0.0},
            {"time": clip.duration, "x": 10 * direction, "y": 4.0},
        ]
        if index % 3 == 0:
            clip.rotation_keyframes = [
                {"time": 0.0, "value": -0.3},
                {"time": clip.duration, "value": 0.3},
            ]
        added += 1
    return added


def add_captions(timeline: Timeline, project=None) -> int:
    if any(clip.role == "caption" and (clip.text or clip.name == "Auto caption")
           for clip in timeline.clips):
        return 0
    videos = _video_clips(timeline)
    segments = list(getattr(project, "segments", []) or [])
    title_end = max((
        clip.end for clip in timeline.clips
        if clip.role == "caption"
        and (clip.name == "Title"
             or (clip.effects or {}).get("title_style"))), default=0.0)
    added = 0
    for index, video in enumerate(videos):
        text = ""
        if index < len(segments):
            text = (segments[index].narration or "").strip()
        if not text:
            continue
        chunks = []
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            wrapped = textwrap.wrap(
                sentence, width=42, break_long_words=False,
                break_on_hyphens=False)
            if wrapped:
                chunks.extend(wrapped)
        if not chunks:
            chunks = [text[:42]]
        span = max(0.8, video.duration / len(chunks))
        for number, chunk in enumerate(chunks):
            start = max(video.start + number * span,
                        title_end + 0.08 if title_end else 0.0)
            timeline.add(TimelineClip(
                source_path="", start=start,
                duration=max(0.55, min(span, video.end - start)),
                track=3, name="Auto caption", media_type="caption",
                role="caption", text=chunk,
                effects={"caption_safe_area": True}))
            added += 1
    return added


def set_cut_style(timeline: Timeline) -> int:
    """Fill unset transitions from the transition grammar.

    Varied styles by boundary position (see
    ``core/agent/editing_skills/transitions_grammar.md``) instead of the
    old all-fade pass. Backward compatible: same signature/return, only
    clips whose transition is still ``None`` are touched, and the first
    story boundary keeps the legacy 0.16s duration. The beat-aware
    orchestrator in ``core.agent.auto_edit`` passes real beats; here the
    beat is inferred from position alone.
    """
    from core.agent.editing_skills.grammar import choose_transition

    videos = _video_clips(timeline)
    total = len(videos)
    changed = 0
    previous = ""
    for index, clip in enumerate(videos):
        if index == 0:
            continue
        if clip.transition is None:
            if index == total - 1 and total >= 3:
                beat = "cliffhanger"
            elif index == 1:
                beat = "setup"
            elif index % 2 == 0:
                beat = "escalation"
            else:
                beat = "scene_change"
            style, duration, _reason = choose_transition({
                "beat": beat,
                "index": index - 1,  # 0-based boundary index
                "total": total,
                "previous": previous,
                "narration": clip.text or "",
            }, prefer_render=False)
            clip.transition = duration
            clip.transition_style = style
            changed += 1
        previous = clip.transition_style or previous
    return changed


def add_music_bed(timeline: Timeline, project) -> bool:
    path = ""
    volume = 0.10
    configured = project.settings.get("music_bed") if project else None
    if isinstance(configured, dict):
        path = str(configured.get("path", ""))
        volume = float(configured.get("volume", volume))
    elif configured:
        path = str(configured)
    if not path or not os.path.exists(path):
        return False
    if any(clip.role == "audio" and clip.audio_bus == "music"
           for clip in timeline.clips):
        return False
    from core.ffmpeg_utils import probe
    source_duration = float(probe(path).get("duration", 0.0) or 0.0)
    if source_duration <= 0:
        return False
    duration = min(float(timeline.duration), source_duration)
    timeline.add(TimelineClip(
        source_path=path, start=0.0, duration=duration, track=2,
        media_type="audio", role="audio", name="Music bed",
        audio_bus="music", volume=volume, duck=True, duck_level=0.25))
    return True


def add_sfx_cues(timeline: Timeline, project) -> int:
    cues = project.settings.get("sfx_cues") if project else None
    if not isinstance(cues, list):
        return 0
    from core.ffmpeg_utils import probe
    added = 0
    for cue in cues:
        if not isinstance(cue, dict):
            continue
        path = str(cue.get("path", ""))
        if not path or not os.path.exists(path):
            continue
        start = max(0.0, float(cue.get("time", 0.0)))
        duration = float(probe(path).get("duration", 0.0) or 0.0)
        if duration <= 0:
            continue
        timeline.add(TimelineClip(
            source_path=path, start=start, duration=duration, track=2,
            media_type="audio", role="audio", name="SFX",
            audio_bus="effects", volume=float(cue.get("volume", 0.7))))
        added += 1
    return added


def quality_score(timeline: Timeline) -> float:
    """Structural editorial score, not an audience score."""
    videos = _video_clips(timeline)
    voices = _voice_clips(timeline)
    if not videos:
        return 0.0
    gaps = sum(
        max(0.0, videos[i + 1].start - videos[i].end)
        for i in range(len(videos) - 1))
    total = max(0.1, timeline.duration)
    score = 8.5
    score -= min(2.5, (gaps / total) * 30)
    if len(videos) > 1 and videos[0].duration > 2.6:
        score -= 0.6
    if len(voices) < max(1, len(videos) // 2):
        score -= 1.0
    if len(voices) > 1:
        audio_gaps = sum(
            max(0.0, voices[i + 1].start - voices[i].end)
            for i in range(len(voices) - 1)
            if voices[i + 1].start - voices[i].end > 0.05)
        score -= min(2.0, audio_gaps * 2.0)
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    if not captions:
        score -= 0.8
    else:
        sorted_caps = sorted(captions, key=lambda clip: clip.start)
        overlaps = sum(
            1 for a, b in zip(sorted_caps, sorted_caps[1:])
            if b.start < a.end - 0.001)
        score -= min(1.5, overlaps * 0.5)
        average_chars = sum(len(clip.text or "") for clip in captions) / len(captions)
        if average_chars > 42:
            score -= 0.4
        density = len(captions) / total
        if density > 0.8:
            score -= 0.3
    sources = [clip.source_path for clip in videos if clip.source_path]
    if len(sources) != len(set(sources)) and not any(
            clip.name == "Cold open" for clip in videos):
        score -= 0.3
    transitions = sum(1 for clip in videos if clip.transition is not None)
    score += min(0.5, transitions * 0.05)
    return round(max(0.0, min(10.0, score)), 1)


def polish_timeline(timeline: Timeline, project=None) -> Timeline:
    """Assembly polish after a story-aware agent edit.

    Does not add a second cold open or reshape the agent's story trims.
    """
    working = copy.deepcopy(timeline)
    close_gaps(working)
    attach_narration(working)
    add_captions(working, project)
    add_panel_motion(working)
    set_cut_style(working)
    from core.agent.asset_library import professional_finish
    professional_finish(working, project)
    align_caption_timing(working)
    from core.agent.quality import normalize_timeline
    normalize_timeline(working, project)
    working._sort()
    return working


def align_caption_timing(timeline: Timeline) -> int:
    """Pull the first caption to the title edge and smooth tiny gaps."""
    captions = sorted(
        (clip for clip in timeline.clips if clip.role == "caption"),
        key=lambda clip: (clip.start, clip.id))
    titles = [clip for clip in captions
              if str(clip.name).lower() == "title"
              or (clip.effects or {}).get("title_style")]
    if not titles or len(captions) <= len(titles):
        return 0
    title_end = max(clip.end for clip in titles)
    body = [clip for clip in captions if clip not in titles]
    changed = 0
    first = body[0]
    if first.start > title_end + 0.15:
        first.start = title_end + 0.03
        if len(body) > 1:
            first.duration = max(0.3, body[1].start - first.start - 0.03)
        changed += 1
    for previous, current in zip(body, body[1:]):
        gap = current.start - previous.end
        if 0.0 < gap <= 1.5:
            previous.duration += max(0.0, gap - 0.02)
            changed += 1
    return changed


def auto_edit(timeline: Timeline, project=None, title: str = "") -> Timeline:
    working = copy.deepcopy(timeline)
    close_gaps(working)
    shape_pacing(working)
    attach_narration(working)
    close_gaps(working)
    attach_narration(working)
    add_captions(working, project)
    add_panel_motion(working)
    add_hook_title(working, title or "THE STORY BEGINS")
    set_cut_style(working)
    if project is not None:
        project.settings.setdefault("frame_fill", "blur")
        project.settings.setdefault("normalize_loudness", True)
        project.settings.setdefault("duck_music", True)
        add_music_bed(working, project)
        add_sfx_cues(working, project)
    from core.agent.quality import normalize_timeline
    normalize_timeline(working, project)
    working._sort()
    return working

