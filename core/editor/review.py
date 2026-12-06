"""Review comments, approvals and version diffs stored beside the project."""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone


def _dir(project_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(project_path)),
                        ".anime_ai_studio")


def _path(project_path: str) -> str:
    return os.path.join(_dir(project_path), "review.json")


class ReviewStore:
    def __init__(self, project_path: str):
        self.project_path = os.path.abspath(project_path)
        self.path = _path(self.project_path)

    def _read(self) -> dict:
        if not os.path.exists(self.path):
            return {"comments": [], "approvals": []}
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            data.setdefault("comments", [])
            data.setdefault("approvals", [])
            return data
        except (OSError, ValueError):
            return {"comments": [], "approvals": []}

    def _write(self, data: dict) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd, temp = tempfile.mkstemp(
            dir=os.path.dirname(self.path), suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def add_comment(self, time: float, text: str,
                    author: str = "user") -> dict:
        if not text.strip():
            raise ValueError("comment text is empty")
        data = self._read()
        row = {
            "id": uuid.uuid4().hex, "time": float(time),
            "text": text.strip(), "author": author,
            "resolved": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        data["comments"].append(row)
        self._write(data)
        return row

    def comments(self) -> list[dict]:
        return sorted(self._read()["comments"],
                      key=lambda item: item.get("time", 0.0))

    def resolve(self, comment_id: str, resolved: bool = True) -> None:
        data = self._read()
        for row in data["comments"]:
            if row.get("id") == comment_id:
                row["resolved"] = bool(resolved)
        self._write(data)

    def approve(self, version_id: str, status: str = "approved",
                reviewer: str = "", note: str = "") -> dict:
        data = self._read()
        row = {
            "version_id": version_id, "status": status,
            "reviewer": reviewer, "note": note,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        data["approvals"].append(row)
        self._write(data)
        return row

    def approvals(self) -> list[dict]:
        return list(self._read()["approvals"])


def diff_payloads(before: dict, after: dict) -> dict:
    old_segments = {str(row.get("id")): row
                    for row in before.get("segments", [])}
    new_segments = {str(row.get("id")): row
                    for row in after.get("segments", [])}
    changed = []
    for key in sorted(set(old_segments) | set(new_segments)):
        old = old_segments.get(key, {})
        new = new_segments.get(key, {})
        if old.get("narration") != new.get("narration"):
            changed.append({
                "segment": key, "field": "narration",
                "before": old.get("narration", ""),
                "after": new.get("narration", "")})
    old_settings = before.get("settings", {})
    new_settings = after.get("settings", {})
    settings = [key for key in set(old_settings) | set(new_settings)
                if old_settings.get(key) != new_settings.get(key)]
    return {
        "segments_before": len(old_segments),
        "segments_after": len(new_segments),
        "narration_changes": changed,
        "settings_changes": sorted(settings),
    }
