"""Tests for the New Project dialog and its project configuration."""
import os
import sys
import uuid

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from unittest.mock import patch

from core.project import Project
from core.render.long_video import _render_settings
from ui.dialogs.new_project import NewProjectDialog


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_defaults_and_shorts_resolution(qapp):
    dialog = NewProjectDialog(theme="dark", default_type="video")
    assert dialog.type_combo.currentData() == "video"
    assert dialog.resolution_combo.currentData() == (1920, 1080, "16:9")
    assert dialog.fps_combo.currentData() == 25
    dialog.close()

    shorts = NewProjectDialog(theme="dark", default_type="shorts")
    assert shorts.resolution_combo.currentData() == (1080, 1920, "9:16")
    shorts.close()


def test_general_config_is_built(qapp):
    name = f"qa_dialog_{uuid.uuid4().hex[:8]}"
    dialog = NewProjectDialog(theme="dark", default_type="comic")
    dialog.name_edit.setText(name)
    dialog.location_edit.setText(os.getcwd())
    dialog.description_edit.setPlainText("Dialog test project")
    dialog.fps_combo.setCurrentIndex(2)
    dialog.quality_combo.setCurrentText("High (CRF 18)")
    dialog.provider_combo.setCurrentIndex(dialog.provider_combo.findData("mock"))
    dialog.accept()

    assert dialog.result() == QDialog.Accepted
    config = dialog.config()
    assert config["name"] == name
    assert config["project_type"] == "comic"
    assert config["source_type"] == "comic"
    assert config["path"].endswith(name + ".json")
    assert config["settings"]["fps"] == 30
    assert config["settings"]["quality_preset"] == "High (CRF 18)"
    assert config["settings"]["description"] == "Dialog test project"
    assert config["import_media"] is True
    assert not os.path.exists(config["path"])
    dialog.close()


def test_render_settings_use_project_settings():
    project = Project()
    project.settings.update({
        "width": 1080, "height": 1920, "fps": 30,
        "quality_preset": "High (CRF 18)",
    })
    assert _render_settings(project) == (1080, 1920, 30, 18)


def test_empty_name_is_rejected(qapp):
    dialog = NewProjectDialog(theme="dark", default_type="video")
    dialog.name_edit.setText("   ")
    with patch.object(QMessageBox, "warning") as warning:
        dialog.accept()
        assert warning.called
    assert dialog.result() != QDialog.Accepted
    assert dialog.config() is None
    dialog.close()
