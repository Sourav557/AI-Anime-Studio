"""Test Phase 2 component alignment, interactive states, and showcase expansion."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.tokens import TOKENS
from ui.theme.components import build_component_qss
from ui.design_system.showcase import DesignSystemShowcase

def test_phase2_component_alignment(tmp_path):
    os.makedirs("docs/screenshots/phase-2", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    dark_qss = build_component_qss("dark")
    light_qss = build_component_qss("light")

    assert "QListWidget" in dark_qss
    assert "QPushButton:hover" in dark_qss
    assert "QLineEdit:focus" in dark_qss
    assert "QCheckBox" in dark_qss

    showcase = DesignSystemShowcase()
    showcase.show()
    app.processEvents()

    # Capture dark component showcase
    showcase.current_theme = "dark"
    showcase.populate_content()
    app.setStyleSheet(dark_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-2/showcase_components_dark.png")

    # Capture light component showcase
    showcase.current_theme = "light"
    showcase.populate_content()
    app.setStyleSheet(light_qss)
    app.processEvents()
    showcase.grab().save("docs/screenshots/phase-2/showcase_components_light.png")

    assert os.path.exists("docs/screenshots/phase-2/showcase_components_dark.png")
    assert os.path.exists("docs/screenshots/phase-2/showcase_components_light.png")

    showcase.close()
