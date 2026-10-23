import sys
import pytest
from PySide6.QtWidgets import QApplication
from ui.components.home_view import HomeView

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app

def test_home_view_init(qapp):
    view = HomeView()
    assert view is not None
    assert view.btn_new is not None
    assert view.btn_open is not None
    assert view.btn_settings is not None
    assert view.recent_list is not None
