"""Tests for provider credential storage and project sanitisation."""
from core.project import Project
from core.security import (
    hydrate_project_secrets, persist_project_secrets,
)


def test_secrets_are_removed_from_saved_project(tmp_path):
    project = Project(settings={
        "voice": "en-US-AndrewNeural",
        "openai_key": "sk-test",
        "elevenlabs_key": "el-test",
    })
    path = tmp_path / "project.json"
    from core.project import save_project
    save_project(project, str(path))
    text = path.read_text(encoding="utf-8")
    assert "sk-test" not in text
    assert "el-test" not in text


def test_secret_store_round_trip(monkeypatch, tmp_path):
    store = {}

    monkeypatch.setattr(
        "core.security.keyring.set_password",
        lambda service, user, value: store.__setitem__((service, user), value))
    monkeypatch.setattr(
        "core.security.keyring.get_password",
        lambda service, user: store.get((service, user)))
    monkeypatch.setattr(
        "core.security.keyring.delete_password",
        lambda service, user: store.pop((service, user), None))

    settings = {"openai_key": "sk-test", "voice": "x"}
    persist_project_secrets(settings, str(tmp_path / "p.json"))
    assert "openai_key" not in settings
    assert store

    hydrate_project_secrets(settings, str(tmp_path / "p.json"))
    assert settings["openai_key"] == "sk-test"


def test_legacy_plaintext_is_migrated(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(
        "core.security.keyring.set_password",
        lambda service, user, value: store.__setitem__((service, user), value))
    monkeypatch.setattr(
        "core.security.keyring.get_password",
        lambda service, user: store.get((service, user)))
    monkeypatch.setattr(
        "core.security.keyring.delete_password",
        lambda service, user: store.pop((service, user), None))
    settings = {"elevenlabs_key": "legacy-key"}
    migrated = hydrate_project_secrets(settings, str(tmp_path / "p.json"))
    assert migrated == 1
    assert settings["elevenlabs_key"] == "legacy-key"
    assert store
