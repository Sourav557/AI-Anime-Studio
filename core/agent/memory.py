"""Persistent series memory and spoiler ledger."""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List


def memory_path(project_path: str | None) -> str | None:
    if not project_path:
        return None
    base = os.path.dirname(os.path.abspath(project_path))
    return os.path.join(base, ".anime_ai_studio", "series_memory.json")


@dataclass
class SeriesMemory:
    path: str | None = None
    data: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, project_path: str | None,
             project=None) -> "SeriesMemory":
        path = memory_path(project_path)
        data: Dict[str, Any] = {}
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = {}
        data.setdefault("series", getattr(project, "name", "Untitled"))
        data.setdefault("episodes", [])
        data.setdefault("characters", [])
        data.setdefault("spoiler_terms", [])
        data.setdefault("continuity", [])
        return cls(path=path, data=data)

    def blocked_terms(self) -> List[str]:
        terms = set()
        for value in self.data.get("spoiler_terms", []):
            text = str(value).strip()
            if text:
                terms.add(text)
        for episode in self.data.get("episodes", []):
            for value in episode.get("spoilers", []):
                text = str(value).strip()
                if text:
                    terms.add(text)
        return sorted(terms)

    def context(self) -> Dict[str, Any]:
        return {
            "series": self.data.get("series", ""),
            "characters": list(self.data.get("characters", [])),
            "prior_episodes": [
                {"name": item.get("name", ""),
                 "summary": item.get("summary", "")}
                for item in self.data.get("episodes", [])[-10:]
            ],
            "continuity": list(self.data.get("continuity", [])),
            "blocked_terms": self.blocked_terms(),
        }

    def record_episode(self, name: str, summary: str,
                       spoilers: List[str] | None = None) -> None:
        episodes = self.data.setdefault("episodes", [])
        for episode in episodes:
            if episode.get("name") == name:
                episode["summary"] = summary
                episode["spoilers"] = list(spoilers or [])
                break
        else:
            episodes.append({
                "name": name, "summary": summary,
                "spoilers": list(spoilers or []),
            })
        self.save()

    def save(self) -> None:
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, self.path)
