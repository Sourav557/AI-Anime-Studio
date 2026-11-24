"""Five-stage pipeline progress from real project data."""
from __future__ import annotations

from typing import List, Tuple

from core.project import Project


def pipeline_progress(project: Project) -> List[Tuple[str, str]]:
    segments = list(getattr(project, "segments", []) or [])
    has_media = bool(segments) or bool(getattr(project, "source_files", []))
    has_script = any((seg.narration or "").strip() for seg in segments)
    has_voice = any(
        getattr(seg.audio, "file", None)
        and __import__("os").path.exists(seg.audio.file)
        for seg in segments)
    sequences = project.settings.get("sequences") or {}
    has_timeline = any(
        (seq.get("timeline") or {}).get("clips")
        for seq in sequences.values() if isinstance(seq, dict))
    has_export = bool(
        project.settings.get("last_export")
        or project.settings.get("output_path"))
    return [
        ("Ingest", "done" if has_media else "pending"),
        ("Script", "done" if has_script else "pending"),
        ("Voice", "done" if has_voice else "pending"),
        ("Assemble", "done" if has_timeline else "pending"),
        ("Export", "done" if has_export else "pending"),
    ]


def progress_text(project: Project) -> str:
    labels = {"done": "✓", "pending": "…"}
    return "  ".join(
        f"{labels[state]} {name}" for name, state in pipeline_progress(project))
