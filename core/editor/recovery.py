"""Crash-safe recovery journal for editor state.

The normal project save is atomic, but a crash between saves can still lose the last
edit. This journal writes a small snapshot after edits and keeps only a bounded
number of generations.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from typing import Optional


class RecoveryJournal:
    def __init__(self, project_path: str, keep: int = 5):
        base = (os.path.dirname(os.path.abspath(project_path))
                if project_path else os.getcwd())
        self.directory = os.path.join(
            base, ".anime_ai_studio", "recovery")
        self.keep = max(1, int(keep))
        os.makedirs(self.directory, exist_ok=True)

    def write(self, snapshot: dict) -> str:
        """Atomically write a recovery snapshot and prune old generations."""
        os.makedirs(self.directory, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target = os.path.join(self.directory, f"recovery_{stamp}.json")
        fd, temp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(snapshot, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
        finally:
            if os.path.exists(temp):
                try:
                    os.remove(temp)
                except OSError:
                    pass
        self._prune()
        return target

    def _prune(self) -> None:
        files = sorted(
            (name for name in os.listdir(self.directory)
             if name.startswith("recovery_") and name.endswith(".json")),
            reverse=True)
        for name in files[self.keep:]:
            try:
                os.remove(os.path.join(self.directory, name))
            except OSError:
                pass

    def latest(self) -> Optional[dict]:
        files = sorted(
            (name for name in os.listdir(self.directory)
             if name.startswith("recovery_") and name.endswith(".json")),
            reverse=True)
        for name in files:
            try:
                with open(os.path.join(self.directory, name),
                          "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                continue
        return None

    def clear(self) -> None:
        for name in os.listdir(self.directory):
            if name.startswith("recovery_"):
                try:
                    os.remove(os.path.join(self.directory, name))
                except OSError:
                    pass
