"""Durable artifact session for one agent editing run."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict


class AgentSession:
    def __init__(self, project_path: str | None, root: str | None = None):
        base = (os.path.dirname(os.path.abspath(project_path))
                if project_path else os.getcwd())
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.root = root or os.path.join(
            base, ".anime_ai_studio", "agent_sessions", stamp)
        os.makedirs(self.root, exist_ok=True)

    def write(self, name: str, value: Any) -> str:
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
        return path

    def record(self, name: str, value: Dict[str, Any]) -> str:
        return self.write(name + ".json", value)
