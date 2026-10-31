"""Tests for importing an external narration script."""
import sys

import pytest
from PySide6.QtWidgets import QApplication

from core.project import Project, Segment, Visual
from core.script_import import apply_script, auto_assign, parse_script
from ui.dialogs.script_import import ScriptImportDialog


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_parse_srt_and_assign_by_time(tmp_path):
    path = tmp_path / "script.srt"
    path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nFirst line.\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\nSecond line.\n",
        encoding="utf-8")
    blocks = parse_script(str(path))
    assert [block.text for block in blocks] == ["First line.", "Second line."]
    project = Project(name="srt")
    project.segments = [
        Segment(id=1, visual=Visual(type="clip", start=0, end=2)),
        Segment(id=2, visual=Visual(type="clip", start=2, end=4)),
    ]
    assignments = auto_assign(blocks, project.segments)
    assert assignments == [0, 1]
    assert apply_script(project, blocks, assignments) == 2
    assert project.segments[1].narration == "Second line."
    assert project.segments[1].user_edited


def test_parse_plain_text_sequentially(tmp_path):
    path = tmp_path / "script.txt"
    path.write_text("One.\n\nTwo.\n\nThree.\n", encoding="utf-8")
    blocks = parse_script(str(path))
    project = Project(name="txt")
    project.segments = [
        Segment(id=1, visual=Visual(type="image")),
        Segment(id=2, visual=Visual(type="image")),
    ]
    assert [block.text for block in blocks] == ["One.", "Two.", "Three."]
    assert auto_assign(blocks, project.segments) == [0, 1, 1]


def test_import_dialog_allows_remapping(qapp, tmp_path):
    path = tmp_path / "script.txt"
    path.write_text("One.\n\nTwo.\n", encoding="utf-8")
    blocks = parse_script(str(path))
    project = Project(name="dialog")
    project.segments = [
        Segment(id=1, visual=Visual(type="image")),
        Segment(id=2, visual=Visual(type="image")),
    ]
    dialog = ScriptImportDialog(project, blocks)
    combo = dialog.table.cellWidget(0, 3)
    combo.setCurrentIndex(combo.findData(1))
    assert dialog.values()[0] == 1
    dialog.close()
