"""Canonical project render entry points."""
from __future__ import annotations

import os
from typing import Callable, Optional

from core.paths import data_dir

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


def render_project_video(
    project, output_path: str,
    on_progress: Optional[Callable[[float], None]] = None,
    cancel_event=None,
) -> None:
    """Render through the editor timeline when one exists.

    Writes to a temp file beside the target and atomically replaces it, so
    a failed/cancelled export never destroys a previous good export.
    """
    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    stem, ext = os.path.splitext(output_path)
    tmp_path = f"{stem}.rendering{ext or '.mp4'}"
    timeline, sequence_map = editor_timeline(project)
    try:
        if timeline is not None:
            from core.editor.render import render_timeline
            work_dir = os.path.join(data_dir(), "render_work")
            os.makedirs(work_dir, exist_ok=True)
            render_timeline(
                timeline, tmp_path, dict(project.settings),
                on_progress=on_progress, work_dir=work_dir,
                cancel_event=cancel_event, sequence_map=sequence_map)
        elif project.source_type == "comic" or all(
                seg.visual.type == "image" for seg in project.segments):
            render_comic_video(project, tmp_path, on_progress=on_progress)
        else:
            render_long_video(project, tmp_path, on_progress=on_progress)
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Render cancelled")
        if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) == 0:
            raise RuntimeError("Render produced no output file")
        os.replace(tmp_path, output_path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
