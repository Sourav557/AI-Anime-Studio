"""Shared project/timeline editing session."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from core.editor.model import Timeline


@dataclass
class EditSession:
    project: Any
    timeline: Timeline
    project_path: Optional[str] = None
    sequences: Dict[str, Any] = field(default_factory=dict)
    active_sequence: str = "seq1"

    def sync_to_project(self, segments=None) -> None:
        """Persist the active sequence and compatibility segments."""
        if not self.sequences:
            self.sequences = {
                self.active_sequence: {
                    "name": self.timeline.name or "Sequence 01",
                    "timeline": self.timeline.to_dict(),
                    "settings": self._settings(),
                }
            }
        else:
            self.sequences[self.active_sequence] = {
                "name": self.timeline.name or "Sequence 01",
                "timeline": self.timeline.to_dict(),
                "settings": self._settings(),
            }
        self.project.settings["sequences"] = self.sequences
        self.project.settings["active_sequence"] = self.active_sequence
        self.project.settings["timeline_outdated"] = False
        self.project.settings["timeline_markers"] = list(self.timeline.markers)
        self.project.segments = (
            list(segments) if segments is not None
            else self.timeline.to_segments())

    def _settings(self) -> Dict[str, Any]:
        settings = self.project.settings
        return {
            "width": int(settings.get("width", 1080)),
            "height": int(settings.get("height", 1920)),
            "fps": int(settings.get("fps", 30) or 30),
            "crossfade": float(settings.get("crossfade", 0.0) or 0.0),
            "quality_preset": settings.get(
                "quality_preset", "Standard (1080p)"),
            "encoder": settings.get("encoder", "libx264"),
        }
