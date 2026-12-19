"""Tests for the editor menu bar, workspace navigation and menu actions."""
import sys
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

import main as app_main
from core.editor.model import Timeline, TimelineClip
from core.project import Project
from main import MainWindow
from ui.components.timeline_editor import (
    LEFT_GUTTER,
    TimelineCanvas,
    TimelineEditorView,
)


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


@pytest.fixture
def editor(qapp):
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    qapp.processEvents()
    window.transition_to_main_editor()
    qapp.processEvents()
    yield window
    window.close()


def test_playhead_drags_across_ruler(qapp):
    canvas = TimelineCanvas()
    canvas.resize(1200, 400)
    timeline = Timeline()
    timeline.add(TimelineClip(
        source_path="", start=0.0, duration=5.0, track=0,
        media_type="image", role="video"))
    canvas.set_timeline(timeline)
    canvas.show()
    qapp.processEvents()
    start = QPoint(LEFT_GUTTER + 40, 10)
    end = QPoint(LEFT_GUTTER + 240, 10)
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(canvas, end)
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, end)
    assert canvas.playhead > 0.2
    canvas.close()


def test_cut_button_splits_at_playhead(qapp):
    project = Project(name="cut-test", source_type="comic", source_files=[])
    project.settings.update({"width": 1080, "height": 1920, "fps": 30})
    view = TimelineEditorView(project=project)
    view.timeline.clips = [TimelineClip(
        source_path="", start=0.0, duration=5.0, track=0,
        media_type="image", role="video")]
    view.canvas.set_timeline(view.timeline)
    view.canvas.playhead = 2.0
    view.split_clip()
    assert len(view.timeline.clips) == 2
    assert any(button.text() == "Cut"
               for button in view.findChildren(QPushButton))
    view.close()


def test_menu_structure(editor):
    titles = [action.text() for action in editor.menu_bar.actions()]
    assert titles == ["&File", "&Edit", "&Tools", "&View", "&Help"]


def test_workspace_navigation(editor):
    pages = {
        "view.ingest": 0, "view.script": 1, "view.shorts": 2, "view.thumbs": 3,
        "view.export": 4, "view.diag": 5, "view.settings": 6, "view.voice": 7,
        "view.assemble": 8,
    }
    for key, index in pages.items():
        editor.handle_menu_action(key)
        assert editor.stack.currentIndex() == index
        assert editor.stage_rail.items[index].selected is True


def test_pipeline_and_activity_can_be_hidden_and_restored(editor, qapp):
    assert editor.stage_rail.isVisible()
    editor.stage_rail.btn_collapse.click()
    qapp.processEvents()
    assert not editor.stage_rail.isVisible()
    assert editor.pipeline_handle.isVisible()

    editor.pipeline_handle.click()
    qapp.processEvents()
    assert editor.stage_rail.isVisible()
    assert not editor.pipeline_handle.isVisible()

    assert not editor.activity_panel.isVisible()
    editor.activity_handle.click()
    qapp.processEvents()
    assert editor.activity_panel.isVisible()
    editor.activity_panel.btn_collapse.click()
    qapp.processEvents()
    assert not editor.activity_panel.isVisible()
    assert editor.activity_handle.isVisible()

    editor.activity_handle.click()
    qapp.processEvents()
    assert editor.activity_panel.isVisible()
    assert not editor.activity_handle.isVisible()

    editor.handle_menu_action("view.pipeline")
    assert not editor.stage_rail.isVisible()
    editor.handle_menu_action("view.pipeline")
    assert editor.stage_rail.isVisible()

    editor.top_bar.btn_pipeline.click()
    assert not editor.stage_rail.isVisible()
    editor.top_bar.btn_pipeline.click()
    assert editor.stage_rail.isVisible()


def test_asset_board_focus_collapses_activity(editor, qapp):
    editor._set_activity_visible(True)
    editor.switch_tab(0)
    editor.switch_ingest_subview(1)
    qapp.processEvents()
    assert editor._asset_focus_active is True
    assert not editor.activity_panel.isVisible()

    editor.switch_ingest_subview(0)
    qapp.processEvents()
    assert editor._asset_focus_active is False
    assert editor.activity_panel.isVisible()


def test_model_selector_uses_vision_models(editor):
    editor.switch_tab(6)
    editor.combo_llm.setCurrentText("ollama")
    assert "qwen2.5vl" in editor.combo_model.currentText()
    editor.combo_model.setCurrentText("llama3.2-vision:11b")
    with patch.object(app_main, "save_project"):
        editor.save_settings()
    assert editor.project.settings["model"] == "llama3.2-vision:11b"


def test_theme_and_activity_actions(editor):
    assert editor.current_theme == "dark"
    editor.handle_menu_action("view.theme")
    assert editor.current_theme == "light"
    editor.handle_menu_action("view.theme")
    assert editor.current_theme == "dark"

    assert not editor.activity_panel.isVisible()
    editor.handle_menu_action("view.activity")
    assert editor.activity_panel.isVisible()
    editor.handle_menu_action("view.activity")
    assert not editor.activity_panel.isVisible()


def test_editor_can_start_without_a_project(qapp):
    from ui.components.timeline_editor import TimelineEditorView
    view = TimelineEditorView(theme="dark")
    assert view.project is not None
    assert len(view.mixer_rows) == 3
    view.close()
    qapp.processEvents()


def test_workspaces_and_focus_monitor(editor):
    editor.handle_menu_action("view.assemble")
    view = editor.page_timeline
    view.workspace_tabs.setCurrentIndex(1)
    assert not view.library_panel.isVisible()
    view.workspace_tabs.setCurrentIndex(0)
    assert view.library_panel.isVisible()
    view.btn_focus.setChecked(True)
    assert not view.timeline_frame.isVisible()
    view.btn_focus.setChecked(False)
    assert view.timeline_frame.isVisible()


def test_generate_and_export_actions(editor):
    with patch.object(editor, "start_pipeline") as start:
        editor.handle_menu_action("gen.transcribe")
        assert start.call_args.args[0] == "transcribe"
        editor.handle_menu_action("gen.analyze")
        assert start.call_args.args[0] == "analyze"
        editor.handle_menu_action("gen.outline")
        assert start.call_args.args[0] == "outline"
        editor.handle_menu_action("gen.script")
        assert start.call_args.args[0] == "script"
        editor.handle_menu_action("gen.voice")
        assert start.call_args.args[0] == "voice"
        editor.handle_menu_action("gen.shorts")
        assert start.call_args.args[0] == "shorts"
        editor.handle_menu_action("gen.thumbs")
        assert start.call_args.args[0] == "thumbnails"
        editor.handle_menu_action("gen.seo")
        assert start.call_args.args[0] == "seo"
        editor.switch_tab(1)
        with patch.object(editor.script_view, "rewrite_selected") as rewrite:
            editor.handle_menu_action("gen.rewrite")
            assert rewrite.called
        editor.handle_menu_action("gen.full")
        assert start.call_args.args[0] == "long"
        editor.handle_menu_action("export.video")
        assert start.call_args.args[0] == "render_only"


def test_file_actions(editor):
    with patch.object(editor.sub_import_panel, "open_file_dialog") as dialog:
        editor.handle_menu_action("file.import")
        assert dialog.called

    with patch.object(app_main, "save_project") as save:
        editor.handle_menu_action("file.save")
        assert save.called

    with patch.object(QMessageBox, "information") as info:
        editor.handle_menu_action("help.quick")
        assert info.called


def test_new_project_menu_rebuilds_editor(editor, qapp):
    config = {
        "name": "QA Editor Project",
        "path": str(app_main.APP_ROOT / "qa_editor_project.json"),
        "location": str(app_main.APP_ROOT),
        "project_type": "video",
        "source_type": "anime",
        "import_media": False,
        "settings": {
            "project_type": "video", "language": "en",
            "voice": "en-US-ChristopherNeural", "llm": "mock",
            "quality_preset": "Standard (1080p)",
            "resolution": "1920x1080", "width": 1920, "height": 1080,
            "fps": 25, "aspect_ratio": "16:9",
        },
    }
    dialog = MagicMock()
    dialog.exec.return_value = QDialog.Accepted
    dialog.config.return_value = config
    with patch.object(app_main, "save_project"), \
            patch.object(app_main, "NewProjectDialog", return_value=dialog):
        editor.handle_menu_action("file.new")
        qapp.processEvents()
    assert editor.project.name == config["name"]
    assert editor.project_path == config["path"]
    assert editor.stack.count() == 9


def test_open_recent_project_rebuilds_editor(editor, qapp, monkeypatch):
    # comic_project.json media lives on the author's Windows drive;
    # the M3 missing-media dialog would block this load test.
    monkeypatch.setenv("ANIME_NO_RELINK_PROMPT", "1")
    editor.open_project_path(str(app_main.APP_ROOT / "comic_project.json"))
    qapp.processEvents()
    assert editor.project.name == "comic_recap"
    assert editor.stack.count() == 9


def test_home_action_returns_to_launcher(editor, qapp):
    editor.handle_menu_action("view.home")
    qapp.processEvents()
    assert editor.home_view.isVisible()
    assert not editor.statusbar.isVisible()


def test_menu_shortcuts(editor, qapp):
    editor.activateWindow()
    qapp.processEvents()
    with patch.object(app_main, "save_project") as save:
        QTest.keyClick(editor, Qt.Key_S, Qt.ControlModifier)
        qapp.processEvents()
        assert save.called

    QTest.keyClick(editor, Qt.Key_2, Qt.ControlModifier)
    qapp.processEvents()
    assert editor.stack.currentIndex() == 1


def test_undo_restores_project_snapshot(editor):
    editor.project.name = "Before"
    editor._push_undo()
    editor.project.name = "After"
    editor.stack.setFocus()
    with patch.object(app_main, "save_project"):
        editor.undo()
    assert editor.project.name == "Before"
