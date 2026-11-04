"""Tests for the Script Studio review and approval workflow."""
import sys
from unittest.mock import patch

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from core.project import Project, Segment, Visual
from ui.components.script_studio import ScriptStudioView


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def make_project():
    project = Project(name="script-test")
    project.source_files = ["samples/test.mp4"]
    project.settings["story_outline"] = "STORY GOAL: Test the arena.\nSTORY OUTLINE:\n- Enter\n- Fight"
    for index in range(1, 4):
        project.add_segment(Segment(
            id=index,
            visual=Visual(type="clip", file="samples/test.mp4",
                          start=(index - 1) * 5.0, end=index * 5.0),
            analysis=f"Beat {index}.",
            narration=f"The hero takes action in beat {index}.",
            word_budget=12,
        ))
    return project


def make_view(qapp):
    view = ScriptStudioView(make_project(), theme="dark")
    view.resize(1000, 700)
    view.show()
    qapp.processEvents()
    return view


def test_script_studio_has_professional_menus(qapp):
    view = make_view(qapp)
    assert view.menu_file.text() == "File"
    assert view.menu_generate.text() == "Generate"
    assert view.menu_edit.text() == "Edit"
    assert view.menu_review.text() == "Review"
    assert len(view.menu_file.menu().actions()) >= 3
    assert len(view.menu_edit.menu().actions()) >= 4
    view.close()


def test_editorial_menu_signals(qapp):
    view = make_view(qapp)
    bible, facts, critic = [], [], []
    view.storyBibleRequested.connect(lambda: bible.append(True))
    view.sceneFactsRequested.connect(lambda: facts.append(True))
    view.criticRequested.connect(lambda: critic.append(True))

    def trigger(menu, text):
        next(action for action in menu.actions() if action.text() == text).trigger()

    trigger(view.menu_generate.menu(), "Edit story bible…")
    trigger(view.menu_generate.menu(), "Extract scene facts")
    trigger(view.menu_review.menu(), "Critique script")
    assert bible == [True]
    assert facts == [True]
    assert critic == [True]
    view.close()


def test_rows_metrics_and_inline_edit(qapp):
    view = make_view(qapp)
    assert view.table.rowCount() == 3
    assert view.metric_segments.value_label.text() == "3"
    assert view.table.item(0, 3).text().endswith("beat 1.")

    view.table.item(0, 3).setText("Short edited line.")
    qapp.processEvents()
    assert view.project.segments[0].narration == "Short edited line."
    assert view.project.segments[0].user_edited is True
    assert view.project.settings["script_approved"] is False
    assert view.table.item(0, 4).text().startswith("3/")
    view.close()


def test_source_column_and_analyze_without_segments(qapp):
    view = make_view(qapp)
    assert "test.mp4" in view.table.item(0, 1).text()
    assert "PySceneDetect" in view.engine_lbl.text()
    assert view.btn_analyze.isEnabled()

    empty = Project(name="empty")
    empty.source_files = ["samples/test.mp4"]
    view2 = ScriptStudioView(empty, theme="dark")
    view2.resize(1000, 700)
    view2.show()
    qapp.processEvents()
    assert view2.btn_analyze.isEnabled()
    assert view2.btn_analyze.text() == "Ingest & analyze source"
    assert not view2.btn_script.isEnabled()
    view.close()
    view2.close()


def test_drag_selects_multiple_rows(qapp):
    view = make_view(qapp)
    table = view.table
    viewport = table.viewport()
    start = table.visualItemRect(table.item(0, 3)).center()
    end = table.visualItemRect(table.item(2, 3)).center()
    for event_type, pos, button, buttons in [
        (QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton),
        (QEvent.MouseMove, end, Qt.NoButton, Qt.LeftButton),
        (QEvent.MouseButtonRelease, end, Qt.LeftButton, Qt.NoButton),
    ]:
        qapp.sendEvent(viewport, QMouseEvent(
            event_type, pos, button, buttons, Qt.NoModifier))
    qapp.processEvents()
    assert sorted({index.row() for index in table.selectedIndexes()}) == [0, 1, 2]
    view.close()


def test_rewrite_and_delete_shortcut(qapp):
    view = make_view(qapp)
    view.table.selectRow(0)
    view.table.setFocus()
    captured = []
    view.rewriteRequested.connect(lambda ids, feedback: captured.append((ids, feedback)))
    with patch.object(
            QInputDialog, "getMultiLineText",
            return_value=("Make it a professional explanation.", True)):
        view.rewrite_selected()
    assert captured == [([1], "Make it a professional explanation.")]

    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        QTest.keyClick(view.table, Qt.Key_Delete)
        qapp.processEvents()
    assert view.table.rowCount() == 2
    view.close()


def test_split_merge_delete(qapp):
    view = make_view(qapp)
    view.table.selectRow(0)
    view.split_selected()
    qapp.processEvents()
    assert len(view.project.segments) == 4
    assert view.project.segments[0].visual.end == 2.5

    view.table.selectRow(0)
    view.merge_selected()
    qapp.processEvents()
    assert len(view.project.segments) == 3

    view.table.selectRow(0)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        view.delete_selected()
    qapp.processEvents()
    assert len(view.project.segments) == 2
    view.close()


def test_filter_and_status_filter(qapp):
    view = make_view(qapp)
    view.filter_input.setText("beat 2")
    qapp.processEvents()
    visible = [row for row in range(3) if not view.table.isRowHidden(row)]
    assert visible == [1]
    view.filter_input.clear()
    view.status_filter.setCurrentText("Empty")
    qapp.processEvents()
    assert all(view.table.isRowHidden(row) for row in range(3))
    view.status_filter.setCurrentText("All statuses")
    view.filter_input.clear()
    qapp.processEvents()
    assert not any(view.table.isRowHidden(row) for row in range(3))
    view.close()


def test_narration_undo_and_redo(qapp):
    view = make_view(qapp)
    original = view.project.segments[0].narration
    view.table.item(0, 3).setText("Changed narration.")
    qapp.processEvents()
    assert view.project.segments[0].narration == "Changed narration."
    view.undo()
    qapp.processEvents()
    assert view.project.segments[0].narration == original
    view.redo()
    qapp.processEvents()
    assert view.project.segments[0].narration == "Changed narration."
    view.close()


def test_fit_selected_to_timing(qapp):
    view = make_view(qapp)
    view.project.segments[0].narration = " ".join(["word"] * 80)
    view.refresh()
    view.table.selectRow(0)
    view.fit_selected()
    qapp.processEvents()
    assert len(view.project.segments[0].narration.split()) <= 12
    view.close()


def test_srt_import_assigns_narration(qapp, tmp_path, monkeypatch):
    view = make_view(qapp)
    source = tmp_path / "input.srt"
    source.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nImported line one.\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\nImported line two.\n",
        encoding="utf-8")
    monkeypatch.setattr(
        "ui.components.script_studio.QFileDialog.getOpenFileName",
        lambda *args, **kwargs: (str(source), "SubRip (*.srt)"))
    view.import_srt()
    qapp.processEvents()
    joined = " ".join(seg.narration for seg in view.project.segments)
    assert "Imported line one." in joined
    assert "Imported line two." in joined
    view.close()


def test_srt_export_and_history(qapp, tmp_path, monkeypatch):
    view = make_view(qapp)
    target = tmp_path / "script.srt"
    monkeypatch.setattr(
        "ui.components.script_studio.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(target), "SubRip (*.srt)"))
    view.export_srt()
    assert target.exists()
    assert "-->" in target.read_text(encoding="utf-8")

    view.save()
    view.table.item(0, 3).setText("Version two.")
    qapp.processEvents()
    view.save()
    assert len(view.project.settings["script_versions"]) >= 2
    with patch.object(QInputDialog, "getItem", return_value=(None, False)):
        view.show_history()
    view.close()


def test_approve_requires_non_empty_narration(qapp):
    project = make_project()
    project.segments[0].narration = ""
    view = ScriptStudioView(project, theme="dark")
    view.resize(1000, 700)
    view.show()
    qapp.processEvents()
    with patch.object(QMessageBox, "warning") as warning:
        view.approve()
        assert warning.called
    assert not project.settings.get("script_approved")
    view.close()


def test_approve_valid_script(qapp):
    view = make_view(qapp)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        view.approve()
    assert view.project.settings["script_approved"] is True
    assert "checks" in view.metric_issues.value_label.text()
    view.close()
