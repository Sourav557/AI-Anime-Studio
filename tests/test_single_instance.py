"""Test the single-instance lock behavior used by the app entry points."""
from PySide6.QtCore import QLockFile


def test_second_instance_lock_fails(tmp_path):
    path = tmp_path / "app.lock"
    first = QLockFile(str(path))
    second = QLockFile(str(path))
    first.setStaleLockTime(30000)
    second.setStaleLockTime(30000)
    assert first.tryLock(100)
    try:
        assert not second.tryLock(100)
    finally:
        second.unlock()
        first.unlock()
