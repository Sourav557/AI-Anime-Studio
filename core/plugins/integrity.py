"""Local integrity signatures for plugin manifests and entries."""
from __future__ import annotations

import hashlib
import json
import os

from core.paths import data_dir
from core.trust import ed25519


def _key_base() -> str:
    return os.path.join(data_dir(), "plugin_keys")


def plugin_hashes(plugin_dir: str) -> dict:
    with open(os.path.join(plugin_dir, "manifest.json"), "rb") as handle:
        manifest_bytes = handle.read()
    manifest = json.loads(manifest_bytes)
    entry = os.path.join(plugin_dir, str(manifest.get("entry", "")))
    if not os.path.exists(entry):
        raise FileNotFoundError(entry)
    entry_bytes = open(entry, "rb").read()
    return {
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "entry_sha256": hashlib.sha256(entry_bytes).hexdigest(),
    }


def sign_plugin(plugin_dir: str) -> str:
    hashes = plugin_hashes(plugin_dir)
    payload = {"alg": "Ed25519", **hashes}
    message = json.dumps(payload, sort_keys=True,
                         separators=(",", ":")).encode()
    payload["signature"] = ed25519.sign(_key_base(), message)
    path = os.path.join(plugin_dir, "plugin.sig")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return path


def verify_plugin(plugin_dir: str) -> bool:
    path = os.path.join(plugin_dir, "plugin.sig")
    if not os.path.exists(path):
        return False
    try:
        payload = json.load(open(path, encoding="utf-8"))
        signature = payload.pop("signature", {})
        expected_hashes = plugin_hashes(plugin_dir)
        if (payload.get("manifest_sha256") != expected_hashes["manifest_sha256"]
                or payload.get("entry_sha256") != expected_hashes["entry_sha256"]):
            return False
        message = json.dumps(payload, sort_keys=True,
                             separators=(",", ":")).encode()
        return ed25519.verify(_key_base(), message, signature)
    except (OSError, ValueError):
        return False
