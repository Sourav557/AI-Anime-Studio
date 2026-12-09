"""Asset-pack platform tests."""
import json
import os
import tempfile
import zipfile
from pathlib import Path

import pytest

from core.assets.application import apply_asset
from core.assets.installer import install_pack, uninstall_pack
from core.assets.registry import AssetRegistry
from core.editor.model import Timeline, TimelineClip


def test_builtin_packs_have_all_core_types():
    registry = AssetRegistry()
    assert not registry.errors
    types = set(registry.types())
    assert {"title", "transition", "overlay", "lut"} <= types
    assert len(registry.assets()) >= 20


def test_apply_title_transition_overlay_lut():
    registry = AssetRegistry()
    timeline = Timeline()
    timeline.add(TimelineClip("a.mp4", 0.0, 4.0, role="video"))
    title = registry.get("title.essential.slam")
    transition = registry.get("transition.essential.wipeleft")
    overlay = registry.get("overlay.essential.vignette")
    lut = registry.get("lut.essential.warm")
    for asset in (title, transition, overlay, lut):
        assert asset is not None
    assert "title" in apply_asset(timeline, title, at=1.0,
                                  params={"text": "HELLO"})
    assert "clip" in apply_asset(timeline, transition, at=0.1)
    assert timeline.clips[0].transition_style == "wipeleft"
    assert "overlay" in apply_asset(timeline, overlay, at=0.0)
    assert "LUT" in apply_asset(timeline, lut)
    assert any(clip.role == "caption" and clip.text == "HELLO"
               for clip in timeline.clips)
    assert any(clip.asset_id == overlay.id for clip in timeline.clips)
    assert any(clip.effects.get("lut_path") for clip in timeline.clips)


def test_install_and_uninstall_pack():
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp) / "pack"
        src.mkdir()
        (src / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "id": "test.pack", "name": "Test",
            "version": "1.0.0",
            "items": [{"id": "test.title", "type": "title",
                       "name": "Test title", "entry": "title.json"}],
        }), encoding="utf-8")
        (src / "title.json").write_text("{}", encoding="utf-8")
        archive = Path(temp) / "pack.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.write(src / "manifest.json", "manifest.json")
            handle.write(src / "title.json", "title.json")
        root = Path(temp) / "packs"
        pack_id = install_pack(str(archive), str(root))
        assert pack_id == "test.pack"
        registry = AssetRegistry(str(root))
        assert registry.get("test.title") is not None
        assert uninstall_pack(pack_id, str(root)) is True
        assert not (root / pack_id).exists()


def test_installer_rejects_path_traversal():
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "evil.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("../evil.txt", "bad")
            handle.writestr("manifest.json", "{}")
        with pytest.raises(Exception):
            install_pack(str(archive), str(Path(temp) / "packs"))
