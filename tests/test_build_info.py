import os

from core.build_info import build_diagnostics, build_id, build_label


def test_build_id_is_stable_and_short():
    first = build_id()
    second = build_id()
    assert first == second
    assert len(first) == 10


def test_build_label_contains_version_and_id():
    label = build_label()
    assert "v1.1.0" in label
    assert build_id() in label


def test_diagnostics_are_paths():
    info = build_diagnostics()
    assert os.path.isabs(info["executable"])
    assert info["version"] == "1.1.0"
