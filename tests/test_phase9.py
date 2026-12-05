"""Test Phase 9: Final visual polish, licenses, and packaging verification."""
import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow

def test_phase9_final_polish_and_spec(tmp_path):
    os.makedirs("docs/screenshots/phase-9", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # Navigate to Timeline Editor (Assemble) to check polished preview
    window.switch_tab(8)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-9/timeline_polished_preview.png")

    assert os.path.exists("AnimeAIStudio.spec")
    assert os.path.exists("THIRD_PARTY_LICENSES.md")
    assert os.path.exists("docs/screenshots/phase-9/timeline_polished_preview.png")

    window.close()
