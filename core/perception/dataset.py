"""Export human-reviewed project data for future model fine-tuning."""
import json
import os
import re
import time
from typing import Any, Dict

from core.project import Project


def _record(project: Project, segment) -> Dict[str, Any]:
    return {
        "project": project.name,
        "segment_id": segment.id,
        "source": segment.visual.file,
        "source_label": segment.source_label,
        "start": segment.visual.start,
        "end": segment.visual.end,
        "analysis": segment.analysis_data or {
            "summary": segment.analysis,
            "characters": segment.characters,
            "confidence": segment.analysis_confidence,
        },
        "analysis_text": segment.analysis,
        "analysis_confidence": segment.analysis_confidence,
        "panel_bbox": segment.panel_bbox,
        "panel_confidence": segment.panel_confidence,
        "narration": segment.narration,
        "user_edited": segment.user_edited,
        "script_approved": bool(project.settings.get("script_approved")),
    }


def export_project_dataset(project: Project, output_path: str) -> str:
    """Write one JSONL record per segment; no copyrighted media is copied."""
    if not project.segments:
        raise ValueError("No segments to export.")
    parent = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(parent, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        for segment in project.segments:
            handle.write(json.dumps(_record(project, segment), ensure_ascii=False) + "\n")
    return output_path


def default_dataset_path(project: Project) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", project.name or "project").strip("_") or "project"
    return os.path.join("logs", "training", f"{slug}_{int(time.time())}.jsonl")
