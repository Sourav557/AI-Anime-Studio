"""Test for Phase 1 theme tokens and before/after screenshots."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from ui.theme.tokens import generate_stylesheet, TOKENS
from main import MainWindow

def test_tokens_and_screenshots():
    os.makedirs("docs/screenshots/phase-1", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    # Test token structure
    assert "color" in TOKENS
    assert "spacing" in TOKENS
    assert "radius" in TOKENS

    # Test stylesheet generator
    dark_qss = generate_stylesheet("dark")
    light_qss = generate_stylesheet("light")
    assert "background-color" in dark_qss
    assert "background-color" in light_qss

    window = MainWindow()
    window.sidebar.setCurrentRow(0) # Media & Import screen
    app.processEvents()

    # Save "before/after" screenshots
    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-1/media_import_dark.png")

    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-1/media_import_light.png")

    assert os.path.exists("docs/screenshots/phase-1/media_import_dark.png")
    assert os.path.exists("docs/screenshots/phase-1/media_import_light.png")
    window.close()
