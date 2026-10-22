"""Test Phase 5: Ensure window is sized properly and captures the Voice Studio correctly."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase5_voice_studio_screenshots_explicit(tmp_path):
    os.makedirs("docs/screenshots/phase-5", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    dark_qss = build_component_qss("dark")
    light_qss = build_component_qss("light")

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # Navigate to Voice Studio (Tab 7)
    window.switch_tab(7)
    app.processEvents()

    # 1. Dark Mode Library
    app.setStyleSheet(dark_qss)
    window.current_theme = "dark"
    window.stage_rail.update_theme("dark")
    window.top_bar.update_theme("dark")
    window.activity_panel.update_theme("dark")
    window.page_voice.update_theme("dark")
    app.processEvents()
    window.grab().save("docs/screenshots/phase-5/voice_studio_library_dark.png")

    # 2. Light Mode Library
    app.setStyleSheet(light_qss)
    window.current_theme = "light"
    window.stage_rail.update_theme("light")
    window.top_bar.update_theme("light")
    window.activity_panel.update_theme("light")
    window.page_voice.update_theme("light")
    app.processEvents()
    window.grab().save("docs/screenshots/phase-5/voice_studio_library_light.png")

    # 3. Dark Mode Voice Design tab
    window.current_theme = "dark"
    app.setStyleSheet(dark_qss)
    window.stage_rail.update_theme("dark")
    window.top_bar.update_theme("dark")
    window.activity_panel.update_theme("dark")
    window.page_voice.update_theme("dark")
    window.page_voice.switch_center_tab(1)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-5/voice_studio_design_dark.png")

    # 4. Dark Mode A/B Compare Drawer open
    window.page_voice.switch_center_tab(0)
    window.page_voice.toggle_compare_drawer()
    app.processEvents()
    window.grab().save("docs/screenshots/phase-5/voice_studio_compare_dark.png")

    assert os.path.exists("docs/screenshots/phase-5/voice_studio_library_dark.png")
    assert os.path.exists("docs/screenshots/phase-5/voice_studio_library_light.png")
    assert os.path.exists("docs/screenshots/phase-5/voice_studio_design_dark.png")
    assert os.path.exists("docs/screenshots/phase-5/voice_studio_compare_dark.png")

    window.close()
