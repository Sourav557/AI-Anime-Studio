import sys
import pytest
from PySide6.QtWidgets import QApplication
from ui.components.import_panel import ImportPanel

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app

def test_import_panel_initialization(qapp):
    panel = ImportPanel()
    assert panel is not None
    assert panel.import_btn is not None
    assert panel.search_input is not None
    assert panel.tabs is not None

def test_add_and_filter_media(qapp):
    panel = ImportPanel()
    panel.add_media(["test_video.mp4", "test_audio.mp3", "test_image.png"])

    assert len(panel.media_items) == 3

    # Test filtering
    panel.filter_media("video")
    # Active tab is All by default, should find test_video.mp4
    current_lw = panel.tabs.currentWidget().list_widget
    assert current_lw.count() == 1
    assert "test_video.mp4" in current_lw.item(0).text()
