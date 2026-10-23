"""Tests for the Script Studio review and approval workflow."""
import sys
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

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
    project.settings["story_outline"] = "STORY GOAL: Test the arena.\nSTORY OUTLINE:\n- Enter\n- Fight"
    for index in range(1, 4):
        project.add_segment(Segment(
            id=index,
            visual=Visual(start=(index - 1) * 5.0, end=index * 5.0),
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
