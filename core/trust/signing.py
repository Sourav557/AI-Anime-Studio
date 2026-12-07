"""Tamper-evident provenance signing with Ed25519 public keys.

The private key stays beside the project; the public key is embedded in the
sidecar for portable verification.
"""
from __future__ import annotations

import json
import os

from core.trust import ed25519


def _key_base(project_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(project_path)),
                        ".anime_ai_studio", "provenance_keys")


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
        "utf-8")


def sign_payload(project_path: str, payload: dict) -> dict:
    body = {k: v for k, v in payload.items() if k != "signature"}
    body["signature"] = ed25519.sign(_key_base(project_path),
                                     _canonical(body))
    return body


def verify_payload(project_path: str, payload: dict) -> bool:
    signature = payload.get("signature")
    if not isinstance(signature, dict):
        return False
    body = {k: v for k, v in payload.items() if k != "signature"}
    return ed25519.verify(_key_base(project_path), _canonical(body),
                          signature)


def sign_sidecar(project_path: str, sidecar_path: str) -> bool:
    if not os.path.exists(sidecar_path):
        return False
    with open(sidecar_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    payload = sign_payload(project_path, payload)
    with open(sidecar_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return True


def verify_sidecar(project_path: str, sidecar_path: str) -> bool:
    with open(sidecar_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    return verify_payload(project_path, payload)
