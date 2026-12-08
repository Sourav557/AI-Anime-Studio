"""Series-wide and contributor-scoped editorial profiles.

Project learning remains the finest signal. A series profile shares stable style,
cautions and accepted tools across episodes in the same folder without copying
project-specific clip decisions.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List


def profile_path(project_path: str | None) -> str:
    if project_path:
        base = os.path.dirname(os.path.abspath(project_path))
    else:
        base = os.path.expanduser("~")
    return os.path.join(base, ".anime_ai_studio", "series_profile.json")


def _load_json(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


@dataclass
class SeriesProfile:
    path: str
    data: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, project_path: str | None) -> "SeriesProfile":
        path = profile_path(project_path)
        data = _load_json(path)
        data.setdefault("version", 1)
        data.setdefault("series", "")
        data.setdefault("preferred_style", {})
        data.setdefault("cautions", [])
        data.setdefault("accepted_tools", {})
        data.setdefault("contributors", [])
        return cls(path=path, data=data)

    def save(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, self.path)

    def context(self) -> Dict[str, Any]:
        return {
            "series": self.data.get("series", ""),
            "preferred_style": dict(self.data.get("preferred_style", {})),
            "cautions": list(self.data.get("cautions", []))[-12:],
            "accepted_tools": dict(self.data.get("accepted_tools", {})),
            "contributors": list(self.data.get("contributors", []))[-12:],
        }

    def record(self, accepted: bool, style: Dict[str, Any] | None = None,
               tools: Iterable[str] = (), note: str = "",
               contributor: str = "local") -> None:
        if accepted:
            for key, value in (style or {}).items():
                if isinstance(value, (str, int, float, bool)):
                    self.data.setdefault("preferred_style", {})[str(key)] = value
            for tool in tools:
                counts = self.data.setdefault("accepted_tools", {})
                counts[str(tool)] = int(counts.get(str(tool), 0)) + 1
        else:
            clean = str(note or "").strip()
            if clean:
                cautions = self.data.setdefault("cautions", [])
                if clean not in cautions:
                    cautions.append(clean[:300])
        author = str(contributor or "local").strip()[:80]
        contributors = self.data.setdefault("contributors", [])
        if author and author not in contributors:
            contributors.append(author)
        self.save()

    def merge_context(self, learning: Dict[str, Any]) -> Dict[str, Any]:
        """Layer series defaults under the project-specific learning context."""
        merged = dict(learning or {})
        context = self.context()
        style = dict(context.get("preferred_style") or {})
        style.update(merged.get("preferred_style") or {})
        merged["preferred_style"] = style
        existing = list(merged.get("cautions") or [])
        for item in context.get("cautions", []):
            if item not in existing:
                existing.append(item)
        merged["cautions"] = existing[-12:]
        merged["series_profile"] = context
        return merged
