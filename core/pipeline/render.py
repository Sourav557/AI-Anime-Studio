"""Canonical project render entry points."""
from __future__ import annotations

from core.editor.model import Timeline
from core.render.long_video import render_comic_video, render_long_video


def editor_timeline(project):
    """Return the current canonical editor timeline and sequence map."""
    if project.settings.get("timeline_outdated"):
        return None, {}
    store = project.settings.get("sequences")
    if not isinstance(store, dict) or not store:
        return None, {}
    active = str(project.settings.get("active_sequence", ""))
    if active not in store:
        active = next(iter(store))
    data = store.get(active, {}).get("timeline")
    if not isinstance(data, dict) or not data.get("clips"):
        return None, {}
    timeline = Timeline.from_dict(data)
    sequence_map = {
        key: value.get("timeline", {}) for key, value in store.items()
        if isinstance(value, dict)}
    return timeline, sequence_map


def render_project_video(project, output_path: str) -> None:
    """Render through the editor timeline when one exists."""
    timeline, sequence_map = editor_timeline(project)
    if timeline is not None:
        from core.editor.render import render_timeline
        render_timeline(
            timeline, output_path, dict(project.settings),
            sequence_map=sequence_map)
        return
    if project.source_type == "comic" or all(
            seg.visual.type == "image" for seg in project.segments):
        render_comic_video(project, output_path)
    else:
        render_long_video(project, output_path)
