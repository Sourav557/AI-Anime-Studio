"""Test Phase 3 shell, stage rail, activity panel, command palette, and capture screenshots."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from ui.components.command_palette import CommandPalette
from main import MainWindow

def test_phase3_shell_and_screenshots(tmp_path):
    os.makedirs("docs/screenshots/phase-3", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    dark_qss = build_component_qss("dark")
    light_qss = build_component_qss("light")

    window = MainWindow()
    window.show()
    app.processEvents()

    # 1. Capture Dark Shell
    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-3/shell_dark.png")

    # 2. Capture Light Shell
    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-3/shell_light.png")

    # 3. Capture Command Palette overlay
    palette = CommandPalette(window)
    palette.show()
    app.processEvents()

    palette.grab().save("docs/screenshots/phase-3/command_palette.png")
    palette.close()

    assert os.path.exists("docs/screenshots/phase-3/shell_dark.png")
    assert os.path.exists("docs/screenshots/phase-3/shell_light.png")
    assert os.path.exists("docs/screenshots/phase-3/command_palette.png")

    window.close()
