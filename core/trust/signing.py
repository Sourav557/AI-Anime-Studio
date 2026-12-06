"""Tamper-evident provenance signing (HMAC-SHA256).

This is NOT C2PA and NOT a public identity signature. It protects a sidecar
from silent edits when verified with the same local project key.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets


def key_path(project_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(project_path)),
                        ".anime_ai_studio", "provenance.key")


def load_key(project_path: str, create: bool = True) -> bytes:
    path = key_path(project_path)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            return bytes.fromhex(handle.read().strip())
    if not create:
        raise FileNotFoundError(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    key = secrets.token_bytes(32)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(key.hex())
    return key


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
        "utf-8")


def sign_payload(project_path: str, payload: dict) -> dict:
    key = load_key(project_path)
    body = {k: v for k, v in payload.items() if k != "signature"}
    signature = hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()
    body["signature"] = {
        "alg": "HMAC-SHA256",
        "key_id": hashlib.sha256(key).hexdigest()[:16],
        "value": signature,
    }
    return body


def verify_payload(project_path: str, payload: dict) -> bool:
    signature = payload.get("signature")
    if not isinstance(signature, dict):
        return False
    key = load_key(project_path, create=False)
    body = {k: v for k, v in payload.items() if k != "signature"}
    expected = hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(signature.get("value", "")))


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
