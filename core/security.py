"""Secure provider-key storage using the OS credential vault.

Keys must never be written to project.json.  On Windows this uses the
Windows Credential Manager via keyring's WinVault backend.
"""
from __future__ import annotations

import hashlib
import os
import sys

import keyring


SECRET_KEYS = ("azure_speech_key", "elevenlabs_key", "openai_key",
               "omniroute_api_key", "openrouter_key")
SERVICE = "AnimeAIStudio"


class SecretStoreError(RuntimeError):
    pass


def _configure_backend():
    if sys.platform == "win32":
        try:
            from keyring.backends.Windows import WinVaultKeyring
            keyring.set_keyring(WinVaultKeyring())
        except Exception:
            pass


_configure_backend()


def _project_id(project_path: str) -> str:
    normalized = os.path.abspath(project_path).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def _username(project_path: str, key: str) -> str:
    return f"{_project_id(project_path)}:{key}"


def set_secret(project_path: str, key: str, value: str) -> None:
    if not value:
        delete_secret(project_path, key)
        return
    try:
        keyring.set_password(SERVICE, _username(project_path, key), value)
    except Exception as exc:
        raise SecretStoreError(
            "Could not write to the Windows Credential Manager. "
            "Provider keys were not saved.") from exc


def get_secret(project_path: str, key: str) -> str:
    try:
        return keyring.get_password(SERVICE, _username(project_path, key)) or ""
    except Exception:
        return ""


def delete_secret(project_path: str, key: str) -> None:
    try:
        keyring.delete_password(SERVICE, _username(project_path, key))
    except Exception:
        pass


def hydrate_project_secrets(settings: dict, project_path: str) -> int:
    """Load secrets into settings and migrate any plaintext legacy values."""
    migrated = 0
    for key in SECRET_KEYS:
        plaintext = settings.get(key)
        if plaintext:
            set_secret(project_path, key, plaintext)
            settings.pop(key, None)
            migrated += 1
        secret = get_secret(project_path, key)
        if secret:
            settings[key] = secret
    return migrated


def persist_project_secrets(settings: dict, project_path: str) -> None:
    """Move secret values from settings to the credential vault."""
    for key in SECRET_KEYS:
        value = settings.get(key)
        if value:
            set_secret(project_path, key, value)
            settings.pop(key, None)
