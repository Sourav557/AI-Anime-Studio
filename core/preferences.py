"""Application preferences (M3 shell): one JSON store in the data dir.

Preferences are app-level defaults. Project settings still live in the
project file; ``apply_to_project_settings`` copies the consumed subset
(provider, snap, autosave, proxy width) into a project's settings dict.

Provider API keys are deliberately NOT stored here: they belong in the
OS credential vault (core.security) and are routed there by the caller.
Any secret-looking key passed to :func:`save_preferences` is dropped.
"""
from __future__ import annotations

import json
import os
import shutil
from typing import Any, Dict, Optional

from core.paths import data_dir

SECRET_KEYS = ("azure_speech_key", "elevenlabs_key", "openai_key",
               "openrouter_key", "omniroute_api_key", "api_key")

DEFAULTS: Dict[str, Any] = {
    # General
    "theme": "dark",
    "language": "en",
    "startup": "home",            # home | last_project
    "recent_view": "list",        # list | grid (home recents)
    # Providers (free/local default; BYOK cloud optional)
    "llm": "ollama",
    "model": "",
    "api_base_url": "",
    # Folders
    "projects_dir": "",
    "cache_dir": "",
    "models_dir": "",             # Piper/Kokoro discovery root
    # Editing
    "snap_enabled": True,
    "autosave_enabled": True,
    "autosave_interval_s": 1,
    "mismatch_action": "ask",     # ask | keep | match
    # Cache
    "cache_max_mb": 2048,         # oldest-first eviction on save
    # Performance
    "proxy_width": 540,
    "render_threads": 0,          # 0 = auto; else x264 -threads
}


def preferences_path() -> str:
    return os.path.join(data_dir(), "preferences.json")


def load_preferences(path: Optional[str] = None) -> Dict[str, Any]:
    """Defaults merged with the stored file; unknown keys are dropped."""
    prefs = dict(DEFAULTS)
    target = path or preferences_path()
    try:
        with open(target, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return prefs
    if isinstance(stored, dict):
        for key in DEFAULTS:
            if key in stored:
                prefs[key] = stored[key]
    return prefs


def save_preferences(prefs: Dict[str, Any],
                     path: Optional[str] = None) -> str:
    """Persist only known, non-secret keys. Returns the file path."""
    clean = {key: prefs.get(key, DEFAULTS[key]) for key in DEFAULTS}
    target = path or preferences_path()
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    temp = target + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(clean, handle, indent=2, ensure_ascii=False)
    os.replace(temp, target)
    return target


def apply_to_project_settings(prefs: Dict[str, Any],
                              settings: Dict[str, Any]) -> Dict[str, Any]:
    """Copy the consumed preference subset into project settings."""
    if "render_threads" in prefs:
        settings["render_threads"] = max(
            0, int(prefs.get("render_threads") or 0))
    for key in ("llm", "model", "api_base_url", "language",
                "snap_enabled", "autosave_enabled",
                "autosave_interval_s", "proxy_width"):
        if key in prefs and prefs[key] not in (None, ""):
            settings[key] = prefs[key]
    return settings


def cache_directory(prefs: Optional[Dict[str, Any]] = None) -> str:
    prefs = prefs or {}
    custom = str(prefs.get("cache_dir") or "").strip()
    if custom:
        return os.path.expanduser(custom)
    return os.path.join(data_dir(), "cache")


def directory_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                continue
    return total


def clear_cache(prefs: Optional[Dict[str, Any]] = None) -> int:
    """Delete cache contents; returns bytes freed. Never follows the
    cache dir itself away: only its children are removed."""
    target = cache_directory(prefs)
    freed = directory_size(target)
    if os.path.isdir(target):
        for name in os.listdir(target):
            child = os.path.join(target, name)
            try:
                if os.path.isdir(child) and not os.path.islink(child):
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    os.remove(child)
            except OSError:
                continue
    return freed


def models_directory(prefs: Optional[Dict[str, Any]] = None) -> str:
    """Configured local-models root ("" = app defaults)."""
    prefs = prefs if prefs is not None else load_preferences()
    return os.path.expanduser(
        str(prefs.get("models_dir") or "").strip())


def enforce_cache_limit(prefs: Optional[Dict[str, Any]] = None) -> int:
    """Evict oldest cache files until within cache_max_mb.

    Returns bytes freed. Only files under the cache directory are
    touched; empty directories are left alone.
    """
    prefs = prefs if prefs is not None else load_preferences()
    limit = max(0, int(prefs.get("cache_max_mb", 2048) or 0)) * 1048576
    if not limit:
        return 0
    target = cache_directory(prefs)
    entries = []
    total = 0
    for root, _dirs, files in os.walk(target):
        for name in files:
            path = os.path.join(root, name)
            try:
                size = os.path.getsize(path)
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            entries.append((mtime, path, size))
            total += size
    freed = 0
    for _mtime, path, size in sorted(entries):
        if total - freed <= limit:
            break
        try:
            os.remove(path)
            freed += size
        except OSError:
            continue
    return freed


def startup_project_path(prefs: Dict[str, Any], recents) -> str:
    """Project to open at launch, or "" for the Home screen."""
    if str((prefs or {}).get("startup") or "home") != "last_project":
        return ""
    for path in recents or []:
        if path and os.path.isfile(path):
            return str(path)
    return ""
