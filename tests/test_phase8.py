"""Test Phase 8 with 15 real segments matching project spec."""
import os
import pytest
import keyring
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.theme.components import build_component_qss
from main import MainWindow
from core.project import Project, Segment, Visual, Audio, Dialogue

def test_phase8_15_segments_timeline(tmp_path):
    os.makedirs("docs/screenshots/phase-8", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    app.processEvents()

    # Populate project with 15 segments
    segs = []
    for i in range(1, 16):
        start = (i - 1) * 4.0
        end = i * 4.0
        segs.append(Segment(
            id=i,
            visual=Visual(start=start, end=end),
            audio=Audio(duration=3.8),
            dialogue=[Dialogue(start=start+0.2, end=end-0.2, text=f"Dialogue {i}")]
        ))
    window.project.segments = segs

    # Navigate to Timeline Editor (Assemble)
    window.switch_tab(8)
    app.processEvents()
    window.grab().save("docs/screenshots/phase-8/timeline_15_segments.png")

    assert os.path.exists("docs/screenshots/phase-8/timeline_15_segments.png")
    window.close()
