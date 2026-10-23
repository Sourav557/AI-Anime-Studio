"""Integration test for the redesigned launcher and light/dark switch."""
import os
import sys
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QLabel, QMessageBox

import main as app_main
from main import MainWindow
from ui.components.home_view import ProjectRow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_home_theme_switch_and_editor_transition(qapp):
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    qapp.processEvents()

    body = window.home_view.findChild(QFrame, "homeBody")
    assert body is not None
    origin = body.mapTo(window.home_view, body.rect().topLeft())
    assert origin.x() == 50
    assert origin.y() == 43
    assert body.width() == window.home_view.width() - 100
    assert body.height() == window.home_view.height() - 77

    logo = window.home_view.logo.pixmap()
    assert not logo.isNull()
    assert logo.width() > 0 and logo.height() > 0

    title = window.home_view.findChild(QLabel, "title")
    assert title is not None
    assert "finished recaps" in title.text()
    assert window.home_view.theme == "dark"
    assert window.current_theme == "dark"

    window.home_view.btn_theme.click()
    qapp.processEvents()
    assert window.home_view.theme == "light"
    assert window.current_theme == "light"

    # The launcher's New Project path must construct every editor screen.
    window.transition_to_main_editor()
    qapp.processEvents()
    assert window.stack.count() == 9
    assert window.stage_rail.theme_name == "light"

    window.switch_tab(8)
    assert window.stack.currentIndex() == 8
    window.close()


@pytest.mark.parametrize("kind,source_type,project_type", [
    ("video", "anime", "video"),
    ("comic", "comic", "comic"),
    ("shorts", "anime", "shorts"),
])
def test_new_project_types(qapp, kind, source_type, project_type):
    config = {
        "name": f"{kind.title()} Project",
        "path": os.path.abspath(f"qa_{kind}_project.json"),
        "location": os.getcwd(),
        "project_type": project_type,
        "source_type": source_type,
        "import_media": False,
        "settings": {
            "project_type": project_type,
            "language": "en",
            "voice": "en-US-ChristopherNeural",
            "llm": "mock",
            "quality_preset": "Standard (1080p)",
            "resolution": "1920x1080",
            "width": 1920,
            "height": 1080,
            "fps": 25,
            "aspect_ratio": "16:9",
        },
    }
    dialog = MagicMock()
    dialog.exec.return_value = QDialog.Accepted
    dialog.config.return_value = config

    with patch("main.save_project"), patch("main.NewProjectDialog", return_value=dialog):
        window = MainWindow()
        window.resize(1280, 720)
        window.show()
        qapp.processEvents()

        card = next(card for card in window.home_view.cards if card.key == kind)
        QTest.mouseClick(card, Qt.LeftButton)
        window.home_view.btn_new.click()
        qapp.processEvents()

        assert window.project.name == config["name"]
        assert window.project_path == config["path"]
        assert window.project.source_type == source_type
        assert window.project.settings["project_type"] == project_type
        assert window.stack.count() == 9
        window.close()


def test_home_voices_and_help_links(qapp):
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    qapp.processEvents()
    links = {button.text(): button for button in window.home_view.links}

    QTest.mouseClick(links["Voices"], Qt.LeftButton)
    qapp.processEvents()
    assert window.stack.currentIndex() == 7
    window.close()

    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    qapp.processEvents()
    links = {button.text(): button for button in window.home_view.links}
    with patch.object(QMessageBox, "information") as info:
        QTest.mouseClick(links["Help"], Qt.LeftButton)
        qapp.processEvents()
        assert info.called
    window.close()


def test_home_command_palette_shortcut(qapp):
    window = MainWindow()
    window.resize(1280, 720)
    window.show()
    window.activateWindow()
    qapp.processEvents()

    with patch.object(app_main.CommandPalette, "exec") as exec_mock:
        QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
        qapp.processEvents()
        assert exec_mock.called
    window.close()


def test_recent_delete_button_only_on_hover(qapp):
    p1 = os.path.abspath("comic_project.json")

    def rows(view):
        return [view.rows_layout.itemAt(i).widget()
                for i in range(view.rows_layout.count())
                if isinstance(view.rows_layout.itemAt(i).widget(), ProjectRow)]

    with patch("ui.components.home_view._read_paths", return_value=[p1]), \
            patch("ui.components.home_view.remove_recent") as remove_mock:
        window = MainWindow()
        window.resize(1280, 720)
        window.show()
        qapp.processEvents()

        assert len(rows(window.home_view)) == 1
        row = rows(window.home_view)[0]
        row.leaveEvent(QEvent(QEvent.Leave))
        assert row.btn_delete.icon().isNull()

        row.enterEvent(QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
        qapp.processEvents()
        assert not row.btn_delete.icon().isNull()

        QTest.mouseClick(row.btn_delete, Qt.LeftButton)
        qapp.processEvents()
        assert len(rows(window.home_view)) == 0
        assert remove_mock.called
        assert not hasattr(window, "stack")
        assert os.path.exists(p1)
        window.close()


def test_new_empty_project_appears_in_recents(qapp):
    path = os.path.abspath("qa_recent_empty_project.json")
    config = {
        "name": "Untitled Project",
        "path": path,
        "location": os.getcwd(),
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
    try:
        window = MainWindow()
        window.resize(1280, 720)
        window.show()
        qapp.processEvents()
        window.create_project(config)
        qapp.processEvents()
        window.go_home()
        qapp.processEvents()

        names = [row.info["name"] for row in window.home_view.findChildren(ProjectRow)]
        assert "Untitled Project" in names
        window.close()
    finally:
        from ui.components.home_view import remove_recent
        remove_recent(path)
        if os.path.exists(path):
            os.remove(path)


def test_default_empty_project_is_hidden(qapp):
    project = os.path.abspath("project.json")
    comic = os.path.abspath("comic_project.json")
    with patch("ui.components.home_view._read_paths", return_value=[project, comic]):
        window = MainWindow()
        window.resize(1280, 720)
        window.show()
        qapp.processEvents()

        names = [row.info["name"] for row in window.home_view.findChildren(ProjectRow)]
        assert "Untitled project" not in names
        assert "comic_recap" in names
        window.close()


def test_home_drop_opens_editor(qapp):
    dropped = os.path.abspath("samples/comic_pages/page_1.jpg")
    with patch("main.save_project"):
        window = MainWindow()
        window.resize(1280, 720)
        window.show()
        qapp.processEvents()
        window.home_view.filesDropped.emit([dropped])
        qapp.processEvents()

        assert window.stack.count() == 9
        assert window.project.source_type == "comic"
        assert dropped in window.sub_import_panel.media_items
        assert window.statusbar is not None
        window.close()
