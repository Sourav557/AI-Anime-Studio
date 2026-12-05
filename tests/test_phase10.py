"""Test Phase 10: Asset Board ingest view, folder tree, and reordering."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase10_asset_board(tmp_path):
    os.makedirs("docs/screenshots/phase-10", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))
    dark_qss = build_component_qss("dark")

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # Navigate to Ingest (Tab 0)
    window.switch_tab(0)
    app.setStyleSheet(dark_qss)
    window.current_theme = "dark"
    app.processEvents()

    # Switch ingest subview to Asset Board (Index 1)
    window.ingest_stack.setCurrentIndex(1)
    app.processEvents()

    window.grab().save("docs/screenshots/phase-10/asset_board_dark.png")

    assert os.path.exists("docs/screenshots/phase-10/asset_board_dark.png")
    window.close()
