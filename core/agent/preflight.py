"""Preflight repair before the agent plans.

Relinks missing media by basename from the project's known sources and the
project folder, removes unrecoverable clips, and repairs caption collisions.
The returned report is explicit; nothing is silently discarded.
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from core.editor.model import Timeline


@dataclass
class PreflightReport:
    relinked: int = 0
    removed: List[str] = field(default_factory=list)
    caption_fixes: int = 0
    notes: List[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.relinked or self.removed or self.caption_fixes)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "relinked": self.relinked, "removed": list(self.removed),
            "caption_fixes": self.caption_fixes, "notes": list(self.notes),
        }


def _candidate_index(project, project_path: str | None) -> Dict[str, str]:
    index: Dict[str, str] = {}
    files = list(getattr(project, "source_files", []) or [])
    if project_path:
        base = Path(project_path).resolve().parent
        for path in base.rglob("*"):
            if path.is_file() and len(index) < 5000:
                files.append(str(path))
    for value in files:
        path = Path(str(value))
        if path.is_file():
            index[path.name.lower()] = str(path)
    return index


def preflight_timeline(timeline: Timeline, project_path: str | None,
                       project=None, drop_missing: bool = True
                       ) -> tuple[Timeline, PreflightReport]:
    from core.agent.quality import normalize_timeline
    report = PreflightReport()
    work = copy.deepcopy(timeline)
    index = _candidate_index(project, project_path)
    missing = []
    for clip in list(work.clips):
        source = str(getattr(clip, "source_path", "") or "")
        if not source or os.path.exists(source):
            continue
        if clip.role == "caption":
            continue
        name = os.path.basename(source).lower()
        replacement = index.get(name, "")
        if replacement:
            clip.source_path = replacement
            report.relinked += 1
            report.notes.append(f"relinked {name}")
        else:
            missing.append(clip)
    if missing and drop_missing:
        for clip in missing:
            report.removed.append(
                f"{clip.role}:{os.path.basename(clip.source_path)}")
            work.remove(clip.id)
        report.notes.append(f"removed {len(missing)} missing clip(s)")
    fixes = normalize_timeline(work, project)
    if fixes:
        report.caption_fixes = len(fixes)
        report.notes.extend(fixes)
        for note in fixes:
            if "collision" in note:
                report.caption_fixes = max(1, report.caption_fixes)
    return work, report
