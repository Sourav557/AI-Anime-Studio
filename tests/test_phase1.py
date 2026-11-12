"""Test for design system tokens, showcase, and updated screenshots."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.tokens import build_qss, TOKENS
from ui.design_system.showcase import DesignSystemShowcase
from main import MainWindow

def test_design_system_and_showcase(tmp_path):
    os.makedirs("docs/screenshots/phase-1", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    # Test QSS build
    dark_qss = build_qss("dark")
    light_qss = build_qss("light")
    assert "#7c5cff" in dark_qss.lower() or "#6E56F8" in dark_qss
    assert "#14141f" in light_qss.lower() or "#F3F4F6" in light_qss

    # 1. Capture Media & Import screen screenshots
    window = MainWindow()
    window.init_main_editor()
    window.switch_tab(0)
    app.processEvents()

    app.setStyleSheet(dark_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-1/media_import_dark.png")

    app.setStyleSheet(light_qss)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-1/media_import_light.png")

    # 2. Capture Showcase window screenshots
    showcase = DesignSystemShowcase()
    showcase.show()
    app.processEvents()

    # Dark showcase
    showcase.current_theme = "dark"
    showcase.populate_content()
    app.setStyleSheet(dark_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-1/showcase_dark.png")

    # Light showcase
    showcase.current_theme = "light"
    showcase.populate_content()
    app.setStyleSheet(light_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-1/showcase_light.png")

    assert os.path.exists("docs/screenshots/phase-1/media_import_dark.png")
    assert os.path.exists("docs/screenshots/phase-1/media_import_light.png")
    assert os.path.exists("docs/screenshots/phase-1/showcase_dark.png")
    assert os.path.exists("docs/screenshots/phase-1/showcase_light.png")

    window.close()
    showcase.close()
