"""Tests for the packaged/runtime application icon."""
import sys

import pytest
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from main import APP_ICON_PATH, MainWindow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_app_icon_assets_exist(qapp):
    assert APP_ICON_PATH.is_file()
    ico = QIcon(str(APP_ICON_PATH))
    assert not ico.isNull()
    assert ico.availableSizes()

    png = APP_ICON_PATH.with_name("app_icon.png")
    assert png.is_file()
    pixmap = QPixmap(str(png))
    assert (pixmap.width(), pixmap.height()) == (256, 256)

    favicon = APP_ICON_PATH.parent / "favicon" / "favicon-32.png"
    assert favicon.is_file()


def test_pyinstaller_uses_the_icon():
    spec = (APP_ICON_PATH.parent.parent.parent / "AnimeAIStudio.spec").read_text(encoding="utf-8")
    assert "icon='ui/assets/app_icon.ico'" in spec


def test_window_has_the_icon(qapp):
    window = MainWindow()
    assert not window.windowIcon().isNull()
    window.close()
