import sys
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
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

def test_media_reorder_persists_in_grid_and_list(qapp):
    from PySide6.QtCore import Qt
    paths = ["a.png", "b.png", "c.png"]
    panel = ImportPanel()
    panel.add_media(paths)
    emitted = []
    panel.media_reordered.connect(lambda items: emitted.append(list(items)))
    for mode in ("grid", "list"):
        panel.media_items = list(paths)
        panel.populate_media()
        panel.set_view_mode(mode)
        lw = panel.tabs.currentWidget().list_widget
        item = lw.takeItem(0)
        lw.insertItem(2, item)
        panel._on_order_changed(lw)
        assert panel.media_items == ["b.png", "c.png", "a.png"]
        assert emitted[-1] == panel.media_items


def test_media_supports_multi_selection(qapp):
    from PySide6.QtWidgets import QAbstractItemView
    panel = ImportPanel()
    panel.add_media(["a.png", "b.png", "c.png"])
    lw = panel.tabs.currentWidget().list_widget
    assert lw.selectionMode() == QAbstractItemView.ExtendedSelection
    lw.setCurrentRow(0)
    lw.item(2).setSelected(True)
    assert len(lw.selectedItems()) == 2


def test_remove_selected_media(qapp, monkeypatch):
    panel = ImportPanel()
    panel.add_media(["a.mp4", "b.png"])
    removed = []
    panel.media_removed.connect(lambda files: removed.extend(files))
    lw = panel.tabs.currentWidget().list_widget
    lw.item(0).setSelected(True)
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    panel.remove_selected()
    assert panel.media_items == ["b.png"]
    assert removed == ["a.mp4"]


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
