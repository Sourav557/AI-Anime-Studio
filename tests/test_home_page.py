"""Integration test for the redesigned launcher and light/dark switch."""
import sys

import pytest
from PySide6.QtWidgets import QApplication, QFrame, QLabel

from main import MainWindow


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
