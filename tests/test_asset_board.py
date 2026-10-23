"""Tests for the media-pool style Asset Board."""
import os
import sys
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.project import Project
from ui.components.asset_board import AssetBoardView


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def make_view(qapp, sources):
    project = Project(name="asset-test")
    project.source_files = list(sources)
    view = AssetBoardView(project, theme="dark")
    view.resize(900, 620)
    view.show()
    qapp.processEvents()
    return project, view


def test_board_renders_and_filters(qapp):
    project, view = make_view(qapp, [
        os.path.abspath("samples/test.mp4"),
        os.path.abspath("samples/comic_pages/page_1.jpg"),
        os.path.abspath("samples/audio/segment_1.wav"),
    ])
    assert len(view._sources()) == 3
    assert len(view.cards) == 3

    view.search.setText("page")
    qapp.processEvents()
    assert len(view.cards) == 1
    assert "page_1.jpg" in view.cards[0].path

    view.search.clear()
    view.type_combo.setCurrentIndex(view.type_combo.findData("Video"))
    qapp.processEvents()
    assert len(view.cards) == 1
    assert view.cards[0].asset["type"] == "Video"

    view.type_combo.setCurrentIndex(view.type_combo.findData("all"))
    qapp.processEvents()
    view.populate_grid()
    view.on_asset_selected(view.cards[0].asset)
    qapp.processEvents()
    assert view.inspector.isVisible()
    assert view.insp_name.text()
    view.close()


def test_reorder_remove_and_add(qapp):
    first = os.path.abspath("samples/comic_pages/page_1.jpg")
    second = os.path.abspath("samples/panels/page_1_panel_1.jpg")
    project, view = make_view(qapp, [first, second])
    view.reorder_assets(first, second)
    assert project.source_files[0] == second
    assert project.source_files[1] == first

    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        view.remove_asset(second)
    assert second not in project.source_files
    assert len(view.cards) == 1
    view.close()


def test_folder_pane_can_be_collapsed(qapp):
    project, view = make_view(qapp, [os.path.abspath("samples/comic_pages/page_1.jpg")])
    assert view.tree_pane.isVisible()
    view.btn_tree.click()
    qapp.processEvents()
    assert not view.tree_pane.isVisible()
    view.btn_tree.click()
    qapp.processEvents()
    assert view.tree_pane.isVisible()
    view.close()


def test_empty_board(qapp):
    project, view = make_view(qapp, [])
    assert len(view.cards) == 0
    assert view.count_lbl.text() == "0 assets"
    view.close()
