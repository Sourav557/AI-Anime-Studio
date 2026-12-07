"""Named parameter presets for plugins."""
from __future__ import annotations

import json
import os
import tempfile

from core.paths import data_dir


class PresetStore:
    def __init__(self, path: str = ""):
        self.path = path or os.path.join(data_dir(), "plugin_presets.json")

    def _read(self) -> dict:
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.path)),
                    exist_ok=True)
        fd, temp = tempfile.mkstemp(
            dir=os.path.dirname(os.path.abspath(self.path)), suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def save(self, plugin_id: str, name: str, values: dict) -> None:
        if not plugin_id or not name.strip():
            raise ValueError("plugin id and preset name are required")
        data = self._read()
        data.setdefault(plugin_id, {})[name.strip()] = dict(values)
        self._write(data)

    def names(self, plugin_id: str) -> list[str]:
        return sorted(self._read().get(plugin_id, {}))

    def load(self, plugin_id: str, name: str) -> dict:
        return dict(self._read().get(plugin_id, {}).get(name, {}))

    def delete(self, plugin_id: str, name: str) -> None:
        data = self._read()
        data.get(plugin_id, {}).pop(name, None)
        self._write(data)
