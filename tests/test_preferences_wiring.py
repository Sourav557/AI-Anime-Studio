"""Stored preferences must be consumed: cache cap, render threads,
models dir, startup project."""
import os
import time

from core.editor.render import _video_encode_base
from core.preferences import (
    apply_to_project_settings, enforce_cache_limit, models_directory,
    startup_project_path)


def test_cache_limit_evicts_oldest_first(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    old = cache / "old.bin"
    new = cache / "new.bin"
    old.write_bytes(b"x" * 600_000)
    new.write_bytes(b"y" * 600_000)
    past = time.time() - 3600
    os.utime(old, (past, past))
    prefs = {"cache_dir": str(cache), "cache_max_mb": 1}
    freed = enforce_cache_limit(prefs)
    assert freed == 600_000
    assert not old.exists() and new.exists()
    assert enforce_cache_limit(prefs) == 0  # now within limit


def test_render_threads_reach_encoder():
    settings = {}
    apply_to_project_settings({"render_threads": 4}, settings)
    assert settings["render_threads"] == 4
    args = _video_encode_base(
        {"width": 1920, "height": 1080, "render_threads": 4})
    assert args[args.index("-threads") + 1] == "4"
    # Auto (0) keeps encoder default; 4K keeps the memory cap.
    args = _video_encode_base({"width": 1920, "height": 1080})
    assert "-threads" not in args
    args = _video_encode_base({"width": 3840, "height": 2160})
    assert args[args.index("-threads") + 1] == "2"
    args = _video_encode_base(
        {"width": 3840, "height": 2160, "render_threads": 8})
    assert args[args.index("-threads") + 1] == "8"
    # Resetting to auto clears a stale explicit project value.
    apply_to_project_settings({"render_threads": 0}, settings)
    assert settings["render_threads"] == 0


def test_models_dir_and_startup(tmp_path):
    assert models_directory({"models_dir": str(tmp_path)}) == str(tmp_path)
    assert models_directory({"models_dir": ""}) == ""
    project = tmp_path / "p.json"
    project.write_text("{}")
    assert startup_project_path(
        {"startup": "home"}, [str(project)]) == ""
    assert startup_project_path(
        {"startup": "last_project"},
        [str(tmp_path / "gone.json"), str(project)]) == str(project)
    assert startup_project_path({"startup": "last_project"}, []) == ""


def test_piper_discovery_uses_models_dir(tmp_path, monkeypatch):
    import core.preferences as prefs_module
    from core.audio.tts_piper import discover_piper_models
    piper_dir = tmp_path / "piper"
    piper_dir.mkdir()
    (piper_dir / "voice.onnx").write_bytes(b"fake")
    monkeypatch.setattr(
        prefs_module, "load_preferences",
        lambda path=None: {"models_dir": str(tmp_path)})
    found = discover_piper_models(str(tmp_path / "nowhere"))
    assert str(piper_dir / "voice.onnx") in found
