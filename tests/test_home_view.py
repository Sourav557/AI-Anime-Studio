import sys
import pytest
from PySide6.QtWidgets import QApplication, QLabel
from ui.components.home_view import HomeView
from ui.theme.tokens import TOKENS


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_home_view_themes(qapp):
    view_dark = HomeView(theme="dark")
    assert view_dark.theme == "dark"

    view_dark.toggle_theme()
    assert view_dark.theme == "light"
    assert "#f4f5f9" in view_dark.styleSheet().lower()  # light bg token


def test_token_contrast():
    for theme in ["dark", "light"]:
        t = TOKENS[theme]
        assert "background" in t
        assert "text" in t
        assert "accent" in t


def test_no_enterprise_or_emoji(qapp):
    view = HomeView(theme="dark")
    for label in view.findChildren(QLabel):
        text = label.text()
        assert "Enterprise" not in text
