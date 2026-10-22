"""Test Phase 2 full real app screenshots and corrected showcase."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from ui.design_system.showcase import DesignSystemShowcase
from main import MainWindow

def test_phase2_real_app_screenshots(tmp_path):
    os.makedirs("docs/screenshots/phase-2", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    dark_qss = build_component_qss("dark")
    light_qss = build_component_qss("light")

    # 1. Real App: Media & Import (Tab 0)
    window = MainWindow()
    window.show()
    app.processEvents()

    window.sidebar.setCurrentRow(0)
    app.processEvents()

    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/media_import_dark.png")

    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/media_import_light.png")

    # 2. Real App: Script & Segments (Tab 1)
    window.sidebar.setCurrentRow(1)
    app.processEvents()

    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/script_segments_dark.png")

    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/script_segments_light.png")

    # 3. Real App: Settings (Tab 6)
    window.sidebar.setCurrentRow(6)
    app.processEvents()

    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/settings_dark.png")

    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-2/settings_light.png")

    # 4. Showcase window screenshots
    showcase = DesignSystemShowcase()
    showcase.show()
    app.processEvents()

    showcase.current_theme = "dark"
    showcase.populate_content()
    app.setStyleSheet(dark_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-2/showcase_components_dark.png")

    showcase.current_theme = "light"
    showcase.populate_content()
    app.setStyleSheet(light_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-2/showcase_components_light.png")

    # Assertions
    assert os.path.exists("docs/screenshots/phase-2/media_import_dark.png")
    assert os.path.exists("docs/screenshots/phase-2/media_import_light.png")
    assert os.path.exists("docs/screenshots/phase-2/script_segments_dark.png")
    assert os.path.exists("docs/screenshots/phase-2/script_segments_light.png")
    assert os.path.exists("docs/screenshots/phase-2/settings_dark.png")
    assert os.path.exists("docs/screenshots/phase-2/settings_light.png")
    assert os.path.exists("docs/screenshots/phase-2/showcase_components_dark.png")
    assert os.path.exists("docs/screenshots/phase-2/showcase_components_light.png")

    window.close()
    showcase.close()
