"""Ed25519 signing helpers using the bundled cryptography package."""
from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)
from cryptography.hazmat.primitives import serialization


def _paths(base: str) -> tuple[str, str]:
    folder = os.path.abspath(base)
    os.makedirs(folder, exist_ok=True)
    return (os.path.join(folder, "signing_private.hex"),
            os.path.join(folder, "signing_public.hex"))


def _load_or_create(base: str):
    private_path, public_path = _paths(base)
    if os.path.exists(private_path) and os.path.exists(public_path):
        private = Ed25519PrivateKey.from_private_bytes(
            bytes.fromhex(open(private_path, encoding="utf-8").read()))
        public = Ed25519PublicKey.from_public_bytes(
            bytes.fromhex(open(public_path, encoding="utf-8").read()))
        return private, public
    private = Ed25519PrivateKey.generate()
    public = private.public_key()
    private_raw = private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
        serialization.NoEncryption())
    public_raw = public.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    open(private_path, "w", encoding="utf-8").write(private_raw.hex())
    open(public_path, "w", encoding="utf-8").write(public_raw.hex())
    return private, public


def public_key(base: str) -> str:
    _private, public = _load_or_create(base)
    raw = public.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def sign(base: str, data: bytes) -> dict:
    private, public = _load_or_create(base)
    signature = private.sign(data)
    raw_public = public.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {
        "alg": "Ed25519",
        "public_key": base64.b64encode(raw_public).decode("ascii"),
        "value": base64.b64encode(signature).decode("ascii"),
    }


def verify(base: str, data: bytes, signature: dict) -> bool:
    try:
        _private, public = _load_or_create(base)
        value = base64.b64decode(str(signature.get("value", "")))
        public.verify(value, data)
        return True
    except Exception:
        return False
