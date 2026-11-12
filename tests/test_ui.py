"""Tests for professional desktop UI smoke test and screenshot generation."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from main import MainWindow

def test_ui_smoke(tmp_path):
    os.makedirs("docs/screenshots", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    window = MainWindow()
    window.show()
    window.init_main_editor()

    # Smoke test switching all tabs/screens
    for index in range(window.stack.count()):
        window.switch_tab(index)
        app.processEvents()

    # Take screenshot of main window
    pixmap = window.grab()
    screenshot_path = "docs/screenshots/main_workspace.png"
    pixmap.save(screenshot_path)
    assert os.path.exists(screenshot_path)
    print(f"UI smoke test passed. Screenshot saved to {screenshot_path}")
    window.close()
