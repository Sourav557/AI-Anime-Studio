"""Representative shot selection for the visual index."""
from __future__ import annotations

from typing import List

from core.storycore.memory import StoryMemory
from core.storycore.schema import ShotRecord


def select_visual_shots(memory: StoryMemory, count: int = 60) -> List[ShotRecord]:
    """Pick temporally even, evidence-rich shots without duplicates."""
    shots = [shot for shot in memory.shots
             if shot.duration > 0.2 and shot.brightness >= 0.18
             and shot.sharpness >= 0.04]
    if not shots or count <= 0:
        return []
    count = min(count, len(shots))
    # start with one shot per scene so every story beat is represented
    selected = []
    for scene in memory.scenes:
        candidates = [shot for shot in shots if shot.id in scene.shot_ids]
        if not candidates:
            continue
        best = max(candidates, key=lambda shot: (
            shot.quality + (0.4 if shot.action else 0.0)
            + min(1.0, shot.duration / 5.0)))
        selected.append(best)
    selected_ids = {shot.id for shot in selected}
    remaining = count - len(selected)
    if remaining > 0:
        pool = [shot for shot in shots if shot.id not in selected_ids]
        step = max(1, len(pool) // remaining)
        selected.extend(pool[::step][:remaining])
    return sorted(selected[:count], key=lambda shot: shot.start)
