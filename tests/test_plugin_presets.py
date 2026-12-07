import pytest

from core.plugins.presets import PresetStore


def test_save_load_and_list(tmp_path):
    store = PresetStore(str(tmp_path / "presets.json"))
    store.save("demo", "soft", {"amount": 0.3})
    store.save("demo", "strong", {"amount": 0.9})
    assert store.names("demo") == ["soft", "strong"]
    assert store.load("demo", "soft") == {"amount": 0.3}
    assert store.names("other") == []


def test_delete_and_invalid(tmp_path):
    store = PresetStore(str(tmp_path / "presets.json"))
    store.save("demo", "soft", {"amount": 0.3})
    store.delete("demo", "soft")
    assert store.names("demo") == []
    with pytest.raises(ValueError):
        store.save("", "x", {})
