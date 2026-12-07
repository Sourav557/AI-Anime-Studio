import json

from core.plugins.integrity import (
    plugin_hashes, sign_plugin, verify_plugin,
)


def make_plugin(root):
    folder = root / "demo.wasm"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({
        "id": "demo.wasm", "name": "Demo", "version": "1.0.0",
        "entry": "plugin.wasm", "api_version": 1, "type": "wasm",
        "permissions": [],
    }), encoding="utf-8")
    (folder / "plugin.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")
    return folder


def test_sign_and_verify(tmp_path):
    folder = make_plugin(tmp_path)
    assert verify_plugin(str(folder)) is False
    sign_plugin(str(folder))
    assert verify_plugin(str(folder)) is True


def test_tampered_entry_fails(tmp_path):
    folder = make_plugin(tmp_path)
    sign_plugin(str(folder))
    (folder / "plugin.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00tampered")
    assert verify_plugin(str(folder)) is False
    assert plugin_hashes(str(folder))["entry_sha256"]
