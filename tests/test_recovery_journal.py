import os

from core.editor.recovery import RecoveryJournal


def test_write_and_read_latest(tmp_path):
    journal = RecoveryJournal(str(tmp_path / "project.json"), keep=2)
    journal.write({"name": "one", "segments": []})
    journal.write({"name": "two", "segments": [1]})
    latest = journal.latest()
    assert latest["name"] == "two"
    assert latest["segments"] == [1]


def test_keeps_bounded_generations(tmp_path):
    journal = RecoveryJournal(str(tmp_path / "project.json"), keep=2)
    for index in range(4):
        journal.write({"index": index})
        import time
        time.sleep(0.01)
    files = [name for name in os.listdir(journal.directory)
             if name.startswith("recovery_")]
    assert len(files) <= 2


def test_clear(tmp_path):
    journal = RecoveryJournal(str(tmp_path / "project.json"))
    journal.write({"index": 1})
    journal.clear()
    assert journal.latest() is None
