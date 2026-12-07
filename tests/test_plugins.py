import json
import os

import pytest

from core.plugins.loader import PluginRegistry
from core.plugins.manifest import PluginManifest, load_manifest


def write_plugin(root, plugin_id="demo.fade", permissions=None):
    folder = root / plugin_id
    folder.mkdir()
    manifest = {
        "id": plugin_id, "name": "Demo Fade", "version": "1.0.0",
        "entry": "plugin.py", "api_version": 1, "type": "effect",
        "license": "MIT", "permissions": permissions or ["timeline.read"],
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8")
    (folder / "plugin.py").write_text(
        "def register(api):\n"
        "    api.register_effect('soft_fade', {'duration': 0.4})\n",
        encoding="utf-8")
    return folder


def test_manifest_rejects_unknown_permission(tmp_path):
    folder = write_plugin(tmp_path, permissions=["root.shell"])
    with pytest.raises(ValueError):
        load_manifest(str(folder))


def test_discover_and_load_effect(tmp_path):
    write_plugin(tmp_path)
    registry = PluginRegistry()
    found = registry.discover(str(tmp_path))
    assert [item.id for item in found] == ["demo.fade"]
    api = registry.load(str(tmp_path / "demo.fade"))
    assert api.effects["soft_fade"]["duration"] == 0.4
    assert registry.effects()["demo.fade:soft_fade"]["duration"] == 0.4


def test_entry_cannot_escape(tmp_path):
    folder = write_plugin(tmp_path)
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["entry"] = "../outside.py"
    (folder / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        load_manifest(str(folder))

def test_manifest_params_schema():
    manifest = PluginManifest(
        "demo.fade", "Demo", "1.0.0", "plugin.py", 1, "effect",
        params={"amount": {"type": "number", "default": 0.5}})
    manifest.validate()
    assert manifest.params["amount"]["default"] == 0.5
