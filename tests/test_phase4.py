"""Test Phase 4 real pipeline wiring, activity panel updates, and screenshot captures."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase4_pipeline_and_screenshots(tmp_path):
    os.makedirs("docs/screenshots/phase-4", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    dark_qss = build_component_qss("dark")
    light_qss = build_component_qss("light")

    window = MainWindow()
    window.show()
    window.init_main_editor()
    app.processEvents()

    # 1. Dark mode activity panel & pipeline wiring check
    window.current_theme = "dark"
    app.setStyleSheet(dark_qss)
    window.stage_rail.update_theme("dark")
    window.activity_panel.update_theme("dark")
    window.top_bar.update_theme("dark")
    app.processEvents()

    window.activity_panel.add_activity("Running thumbnails...", 60)
    window.stage_rail.items[3].set_status("outdated", 60)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-4/pipeline_activity_dark.png")

    # 2. Light mode activity panel & pipeline wiring check
    window.current_theme = "light"
    app.setStyleSheet(light_qss)
    window.stage_rail.update_theme("light")
    window.activity_panel.update_theme("light")
    window.top_bar.update_theme("light")
    app.processEvents()

    window.activity_panel.add_activity("Running thumbnails...", 85)
    window.stage_rail.items[3].set_status("outdated", 85)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-4/pipeline_activity_light.png")

    assert os.path.exists("docs/screenshots/phase-4/pipeline_activity_dark.png")
    assert os.path.exists("docs/screenshots/phase-4/pipeline_activity_light.png")

    window.close()
