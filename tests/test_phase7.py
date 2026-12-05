"""Test Phase 7: Light Mode Voice Studio, Timeline Editor, and full test suite verification."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase7_light_mode_and_timeline(tmp_path):
    os.makedirs("docs/screenshots/phase-7", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    light_qss = build_component_qss("light")
    dark_qss = build_component_qss("dark")

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # 1. Light Mode Voice Studio
    window.switch_tab(7)
    app.setStyleSheet(light_qss)
    window.current_theme = "light"
    window.stage_rail.update_theme("light")
    window.top_bar.update_theme("light")
    window.activity_panel.update_theme("light")
    window.page_voice.update_theme("light")
    app.processEvents()
    window.grab().save("docs/screenshots/phase-7/voice_studio_light.png")

    # 2. Timeline Editor (Dark Mode)
    window.switch_tab(8)
    app.setStyleSheet(dark_qss)
    window.current_theme = "dark"
    window.stage_rail.update_theme("dark")
    window.top_bar.update_theme("dark")
    window.activity_panel.update_theme("dark")
    window.page_timeline.update_theme("dark")
    app.processEvents()
    window.grab().save("docs/screenshots/phase-7/timeline_editor_dark.png")

    assert os.path.exists("docs/screenshots/phase-7/voice_studio_light.png")
    assert os.path.exists("docs/screenshots/phase-7/timeline_editor_dark.png")

    window.close()
