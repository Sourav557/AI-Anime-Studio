"""Character-name continuity tracking across analyzed segments."""
from collections import Counter
from typing import Dict, List

from core.project import Project


def character_timeline(project: Project) -> Dict[str, List[int]]:
    """Map normalized character names to the segment ids where they appear."""
    timeline: Dict[str, List[int]] = {}
    for segment in project.segments:
        for name in segment.characters:
            cleaned = name.strip()
            if not cleaned:
                continue
            timeline.setdefault(cleaned, []).append(segment.id)
    return timeline


def character_summary(project: Project) -> str:
    timeline = character_timeline(project)
    if not timeline:
        return "No recurring characters detected yet."
    counts = Counter({name: len(ids) for name, ids in timeline.items()})
    return ", ".join(f"{name} ({count})" for name, count in counts.most_common())
