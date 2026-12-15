"""Narration-master visual planning and timeline compilation."""
from __future__ import annotations

from typing import Iterable, List

from core.editor.model import Timeline, TimelineClip
from core.storycore.memory import StoryMemory
from core.storycore.schema import (
    NarrationLine, RecapPlan, ShotRecord, VisualChoice,
)


def plan_visuals(lines: Iterable[NarrationLine], memory: StoryMemory,
                 max_reuse_window: int = 3, feedback=None,
                 skip_intro: float = 75.0,
                 skip_outro: float = 90.0) -> RecapPlan:
    """Monotonic scene-aware planning; never cycles early shots."""
    lines = list(lines)
    plan = RecapPlan()
    if not lines or not memory.shots:
        return plan
    duration = max(shot.end for shot in memory.shots)
    content_start = min(duration, skip_intro)
    content_end = max(content_start + 1.0, duration - skip_outro)
    used = set()
    for index, line in enumerate(lines):
        position = content_start + ((index + 0.5) / len(lines)) * (
            content_end - content_start)
        preferred = [shot for shot in memory.shots
                     if shot.id == line.shot_id and shot.id not in used]
        scene = memory.scene_at(position)
        pool = [shot for shot in memory.shots
                if shot.id not in used and content_start <= shot.start <= content_end]
        if scene is not None:
            in_scene = [shot for shot in pool if shot.id in scene.shot_ids]
            if in_scene:
                pool = in_scene
        if not pool:
            pool = [shot for shot in memory.shots if shot.id not in used]
        if preferred:
            shot = preferred[0]
        else:
            if feedback is not None:
                pool = feedback.rank(pool)
            wanted = {name.lower() for name in line.characters}
            shot = min(pool, key=lambda item: (
                -len(wanted & {n.lower() for n in item.characters}),
                abs(item.start - position),
                -item.quality))
        target = max(0.4, float(line.target_seconds))
        span = min(shot.duration, max(target, 1.0))
        choice = VisualChoice(line.id, shot.id, shot.start,
                              min(shot.end, shot.start + span), 1.0)
        plan.lines.append(line)
        plan.choices.append(choice)
        used.add(shot.id)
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
