"""Post-edit quality gate for agent output."""
from __future__ import annotations

from typing import List

from core.editor.model import Timeline, TimelineClip


def _source_texts(project) -> set:
    values = set()
    for segment in getattr(project, "segments", []) or []:
        for dialogue in getattr(segment, "dialogue", []) or []:
            text = (getattr(dialogue, "text", "") or "").strip().lower()
            if text:
                values.add(text)
    return values


def repair_caption_collisions(timeline: Timeline) -> int:
    captions = sorted(
        (clip for clip in timeline.clips if clip.role == "caption"),
        key=lambda clip: (clip.start, clip.end, clip.id))
    repaired = 0
    kept: List[TimelineClip] = []
    for clip in captions:
        if not kept:
            kept.append(clip)
            continue
        previous = kept[-1]
        if clip.start >= previous.end - 0.001:
            kept.append(clip)
            continue
        # Preserve the earlier caption and trim it to end before the next
        # caption. If even a minimum caption cannot fit, drop the later one.
        new_duration = clip.start - previous.start - 0.03
        if new_duration >= 0.08:
            previous.duration = new_duration
            kept.append(clip)
            repaired += 1
        else:
            timeline.remove(clip.id)
            repaired += 1
    return repaired


def clamp_grades(timeline: Timeline) -> int:
    changed = 0
    for clip in timeline.clips:
        effects = clip.effects
        limits = {
            "brightness": (-0.12, 0.12),
            "contrast": (0.85, 1.20),
            "saturation": (0.80, 1.30),
            "temperature": (-20.0, 20.0),
        }
        for key, (low, high) in limits.items():
            if key in effects:
                value = max(low, min(high, float(effects[key])))
                if value != effects[key]:
                    effects[key] = value
                    changed += 1
    return changed


def remove_source_captions(timeline: Timeline, project=None) -> int:
    source = _source_texts(project)
    removed = 0
    for clip in list(timeline.clips):
        if clip.role != "caption":
            continue
        text = (clip.text or "").strip()
        lower = text.lower()
        looks_like_source = (
            lower in source
            or (text.isupper() and len(text.split()) <= 2
                and not any(char in text for char in ".!?"))
        )
        if looks_like_source:
            timeline.remove(clip.id)
            removed += 1
    return removed


def normalize_timeline(timeline: Timeline, project=None) -> List[str]:
    """Apply safe quality fixes; return human-readable notes."""
    notes = []
    removed = remove_source_captions(timeline, project)
    if removed:
        notes.append(f"removed {removed} source-text caption(s)")
    repaired = repair_caption_collisions(timeline)
    if repaired:
        notes.append(f"repaired {repaired} caption collision(s)")
    clamped = clamp_grades(timeline)
    if clamped:
        notes.append(f"clamped {clamped} grade value(s)")
    return notes
