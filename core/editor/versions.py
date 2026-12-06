"""Content-addressed local project versions for review and rollback."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone


class VersionStore:
    def __init__(self, project_path: str):
        self.project_path = os.path.abspath(project_path)
        self.root = os.path.join(
            os.path.dirname(self.project_path), ".anime_ai_studio", "versions")

    def _ensure(self) -> None:
        os.makedirs(self.root, exist_ok=True)

    def create(self, project, label: str = "") -> dict:
        self._ensure()
        payload = project.to_dict()
        data = json.dumps(payload, indent=2, sort_keys=True,
                          ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        created_ns = time.time_ns()
        version_id = f"{created_ns}_{digest[:12]}"
        while os.path.exists(os.path.join(self.root, f"{version_id}.json")):
            created_ns += 1
            version_id = f"{created_ns}_{digest[:12]}"
        path = os.path.join(self.root, f"{version_id}.json")
        fd, temp = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)
        meta = {
            "id": version_id, "label": label, "hash": digest,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_ns": created_ns,
            "path": path, "segments": len(payload.get("segments", [])),
        }
        with open(os.path.join(self.root, f"{version_id}.meta.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=2)
        return meta

    def list(self) -> list[dict]:
        if not os.path.isdir(self.root):
            return []
        items = []
        for name in os.listdir(self.root):
            if not name.endswith(".meta.json"):
                continue
            try:
                with open(os.path.join(self.root, name),
                          encoding="utf-8") as handle:
                    items.append(json.load(handle))
            except (OSError, ValueError):
                continue
        return sorted(items, key=lambda item: item.get("created_ns", 0),
                      reverse=True)

    def payload(self, version_id: str) -> dict:
        path = os.path.join(self.root, f"{version_id}.json")
        if not os.path.exists(path):
            raise FileNotFoundError(version_id)
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
