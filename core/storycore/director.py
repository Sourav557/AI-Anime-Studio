"""Narration-master visual planning and timeline compilation."""
from __future__ import annotations

from typing import Iterable, List

from core.editor.model import Timeline, TimelineClip
from core.storycore.memory import StoryMemory
from core.storycore.schema import (
    NarrationLine, RecapPlan, ShotRecord, VisualChoice,
)


def plan_visuals(lines: Iterable[NarrationLine], memory: StoryMemory,
                 max_reuse_window: int = 3, feedback=None) -> RecapPlan:
    plan = RecapPlan()
    recent: List[str] = []
    for index, line in enumerate(lines):
        preferred = [shot for shot in memory.shots
                     if shot.id == line.shot_id and shot.visual]
        candidates = preferred or memory.shots_for(line.characters, line.emotion)
        candidates = [shot for shot in candidates
                      if shot.id not in recent]
        if not candidates:
            candidates = memory.shots_for(line.characters, line.emotion) \
                or memory.shots
        if feedback is not None:
            candidates = feedback.rank(candidates)
        if not candidates:
            continue
        shot = candidates[0]
        target = max(0.4, float(line.target_seconds))
        span = min(shot.duration, target)
        speed = 1.0
        choice = VisualChoice(
            line.id, shot.id, shot.start,
            min(shot.end, shot.start + span), speed)
        plan.lines.append(line)
        plan.choices.append(choice)
        recent.append(shot.id)
        recent = recent[-max_reuse_window:]
    return plan


def compile_recap(plan: RecapPlan, memory: StoryMemory) -> Timeline:
    by_id = {shot.id: shot for shot in memory.shots}
    timeline = Timeline()
    cursor = 0.0
    for choice in plan.choices:
        shot = by_id.get(choice.shot_id)
        if shot is None:
            continue
        line = next((item for item in plan.lines
                     if item.id == choice.line_id), None)
        target = max(0.1, line.target_seconds if line else choice.duration)
        duration = max(choice.duration, target)
        timeline.add(TimelineClip(
            shot.source, cursor, duration, in_point=choice.in_point,
            track=0, name=f"scene {shot.scene_id or ''}",
            media_type="video", role="video", speed=choice.speed,
            source_duration=choice.duration))
        if line is not None:
            timeline.add(TimelineClip(
                "", cursor, target, track=3, media_type="caption",
                role="caption", name="Narration", text=line.text))
        cursor += duration
    timeline._sort()
    return timeline
