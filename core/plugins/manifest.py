"""Plugin manifest validation and permission policy."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import re


API_VERSION = 1
PERMISSIONS = {
    "project.read", "project.write", "timeline.read", "timeline.write",
    "render", "ui", "filesystem", "network", "models",
}
TYPES = {"effect", "ai", "import", "export", "workflow", "wasm"}
_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,63}$")


@dataclass
class PluginManifest:
    id: str
    name: str
    version: str
    entry: str
    api_version: int = API_VERSION
    plugin_type: str = "effect"
    license: str = ""
    description: str = ""
    permissions: list[str] = field(default_factory=list)
    params: dict = field(default_factory=dict)

    def validate(self) -> None:
        if not _ID.match(self.id):
            raise ValueError(f"invalid plugin id: {self.id}")
        if not self.name.strip():
            raise ValueError("plugin name is required")
        if not re.match(r"^\d+\.\d+\.\d+$", self.version):
            raise ValueError(f"invalid version: {self.version}")
        if self.api_version != API_VERSION:
            raise ValueError(
                f"unsupported plugin API {self.api_version}")
        if self.plugin_type not in TYPES:
            raise ValueError(f"invalid plugin type: {self.plugin_type}")
        unknown = sorted(set(self.permissions) - PERMISSIONS)
        if unknown:
            raise ValueError(f"unknown permissions: {', '.join(unknown)}")
        if not self.entry or os.path.isabs(self.entry) or ".." in self.entry:
            raise ValueError("entry must be a relative path inside the plugin")
        for key, spec in self.params.items():
            if not isinstance(spec, dict):
                raise ValueError(f"param {key} must be an object")
            if spec.get("type", "number") not in (
                    "number", "integer", "string", "boolean"):
                raise ValueError(f"param {key} has invalid type")
            if "default" not in spec:
                raise ValueError(f"param {key} needs a default")

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "version": self.version,
            "entry": self.entry, "api_version": self.api_version,
            "type": self.plugin_type, "license": self.license,
            "description": self.description,
            "permissions": list(self.permissions),
            "params": dict(self.params),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PluginManifest":
        return cls(
            id=str(data.get("id", "")), name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            entry=str(data.get("entry", "")),
            api_version=int(data.get("api_version", 0)),
            plugin_type=str(data.get("type", "effect")),
            license=str(data.get("license", "")),
            description=str(data.get("description", "")),
            permissions=list(data.get("permissions", [])),
            params=dict(data.get("params", {})))


def load_manifest(plugin_dir: str) -> PluginManifest:
    path = os.path.join(plugin_dir, "manifest.json")
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, encoding="utf-8") as handle:
        manifest = PluginManifest.from_dict(json.load(handle))
    manifest.validate()
    return manifest
