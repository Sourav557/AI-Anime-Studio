"""Plugin discovery and declarative registration."""
from __future__ import annotations

import importlib.util
import os
import sys

from core.plugins.manifest import PluginManifest, load_manifest


class PluginAPI:
    def __init__(self, manifest: PluginManifest):
        self.manifest = manifest
        self.effects: dict[str, dict] = {}
        self.exporters: dict[str, dict] = {}

    def register_effect(self, name: str, params: dict | None = None) -> None:
        if self.manifest.plugin_type not in ("effect", "workflow"):
            raise PermissionError("plugin is not an effect plugin")
        self.effects[str(name)] = dict(params or {})

    def register_exporter(self, name: str, options: dict | None = None) -> None:
        if self.manifest.plugin_type != "export":
            raise PermissionError("plugin is not an export plugin")
        self.exporters[str(name)] = dict(options or {})


class PluginRegistry:
    def __init__(self):
        self.plugins: dict[str, PluginAPI] = {}

    def discover(self, root: str) -> list[PluginManifest]:
        found = []
        if not os.path.isdir(root):
            return found
        for name in sorted(os.listdir(root)):
            folder = os.path.join(root, name)
            if not os.path.isdir(folder):
                continue
            try:
                found.append(load_manifest(folder))
            except (OSError, ValueError):
                continue
        return found

    def load(self, plugin_dir: str) -> PluginAPI:
        manifest = load_manifest(plugin_dir)
        entry = os.path.abspath(os.path.join(plugin_dir, manifest.entry))
        if not entry.startswith(os.path.abspath(plugin_dir) + os.sep):
            raise ValueError("plugin entry escapes its directory")
        if not os.path.exists(entry):
            raise FileNotFoundError(entry)
        module_name = f"anime_plugin_{manifest.id.replace('.', '_')}"
        spec = importlib.util.spec_from_file_location(module_name, entry)
        if spec is None or spec.loader is None:
            raise ImportError(entry)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        api = PluginAPI(manifest)
        register = getattr(module, "register", None)
        if not callable(register):
            raise ValueError("plugin entry must define register(api)")
        register(api)
        self.plugins[manifest.id] = api
        return api

    def effects(self) -> dict[str, dict]:
        merged = {}
        for api in self.plugins.values():
            for name, params in api.effects.items():
                merged[f"{api.manifest.id}:{name}"] = params
        return merged
