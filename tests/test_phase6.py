"""Test Phase 6: Ensure Timeline Editor and Assemble stage routing work correctly."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase6_timeline_editor(tmp_path):
    os.makedirs("docs/screenshots/phase-6", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # Navigate to Assemble / Timeline Editor (Tab 8)
    window.switch_tab(8)
    app.processEvents()

    assert window.stack.currentIndex() == 8
    assert window.stage_rail.items[8].selected is True

    window.close()
