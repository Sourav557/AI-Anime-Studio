"""Write pipeline results into the canonical editor timeline."""
from __future__ import annotations

from typing import Optional

from core.editor.model import Timeline
from core.editor.source_text import detect_project_captions


def _resolve_caption_mode(project) -> None:
    if project.settings.get("caption_mode") != "auto":
        return
    result = detect_project_captions(project)
    project.settings["source_caption_detection"] = result
    project.settings["caption_mode"] = (
        "safe_area" if result.get("has_source_captions") else "burn_in")


def ensure_timeline(project) -> Optional[Timeline]:
    """Build or refresh the active editor sequence from project segments.

    Pipeline stages call this after changing visuals or narration so the editor
    and the final render always see the current result.
    """
    if not getattr(project, "segments", None):
        return None
    _resolve_caption_mode(project)
    timeline = Timeline.from_project(project)
    # Preserve user/agent-added clips (titles, overlays, extra media) from
    # the existing sequence: pipeline stages call this after voice/ingest
    # and previously wiped every manual Assemble edit without warning.
    existing_store = project.settings.get("sequences")
    active_id = str(project.settings.get("active_sequence", "") or "seq1")
    if isinstance(existing_store, dict):
        existing = (existing_store.get(active_id) or {}).get("timeline") or {}
        try:
            old = Timeline.from_dict(existing)
        except Exception:
            old = None
        if old is not None:
            pipeline_names = ("Scene ", "Narration ")
            for clip in old.clips:
                is_pipeline = (
                    clip.name.startswith(pipeline_names)
                    or clip.name == "Caption"
                    or clip.role in ("audio", "caption"))
                if not is_pipeline:
                    timeline.add(clip)
            if old.markers and not timeline.markers:
                timeline.markers = old.markers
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
