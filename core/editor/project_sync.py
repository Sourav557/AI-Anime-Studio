"""Write pipeline results into the canonical editor timeline."""
from __future__ import annotations

from typing import Optional

from core.editor.model import Timeline


def ensure_timeline(project) -> Optional[Timeline]:
    """Build or refresh the active editor sequence from project segments.

    Pipeline stages call this after changing visuals or narration so the editor
    and the final render always see the current result.
    """
    if not getattr(project, "segments", None):
        return None
    timeline = Timeline.from_project(project)
    sequence_id = str(project.settings.get("active_sequence", "") or "seq1")
    store = project.settings.get("sequences")
    if not isinstance(store, dict):
        store = {}
    settings = {
        "width": int(project.settings.get("width", 1080)),
        "height": int(project.settings.get("height", 1920)),
        "fps": int(project.settings.get("fps", 30) or 30),
        "crossfade": float(project.settings.get("crossfade", 0.0) or 0.0),
        "quality_preset": project.settings.get(
            "quality_preset", "Standard (1080p)"),
        "encoder": project.settings.get("encoder", "libx264"),
    }
    store[sequence_id] = {
        "name": timeline.name or "Sequence 01",
        "timeline": timeline.to_dict(),
        "settings": settings,
    }
    project.settings["sequences"] = store
    project.settings["active_sequence"] = sequence_id
    project.settings["timeline_outdated"] = False
    return timeline
