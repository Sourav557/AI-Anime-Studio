"""Capture a populated timeline at 1280."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ANIME_NO_RECOVERY_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from core.editor.model import TimelineClip
from core.project import Project, Segment, Visual
from main import MainWindow
from ui.theme.components import build_component_qss


def main() -> int:
    app = QApplication.instance() or QApplication([])
    for name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)
    app.setFont(QFont("Segoe UI", 10))
    project = Project(name="Timeline audit", source_type="comic",
                      source_files=[])
    image = os.path.abspath("acceptance/pilot_5.png")
    project.segments = [
        Segment(id=index + 1, visual=Visual(
            type="image", file=image, start=index * 2.0,
            end=index * 2.0 + 2.0), narration=f"Line {index + 1}")
        for index in range(6)
    ]
    window = MainWindow()
    window.project = project
    app.setStyleSheet(build_component_qss("dark"))
    window.show()
    window.init_main_editor()
    window.resize(1280, 800)
    window.switch_tab(8)
    page = window.page_timeline
    page.canvas.set_timeline(page.timeline)
    page.timeline.clips = [
        TimelineClip(source_path=image, start=index * 2.0, duration=2.0,
                     track=0, media_type="image", role="video",
                     name=f"Panel {index + 1}")
        for index in range(6)
    ]
    page.canvas.set_timeline(page.timeline)
    page.canvas.selected_id = page.timeline.clips[2].id
    page.canvas.update()
    app.processEvents()
    path = os.path.join("docs", "screenshots", "ui_audit",
                        "edit_populated_1280.png")
    window.grab().save(path)
    page.selected_id = page.timeline.clips[2].id
    page.monitor_tabs.setCurrentIndex(1)
    app.processEvents()
    source_path = os.path.join("docs", "screenshots", "ui_audit",
                               "edit_source_1280.png")
    window.grab().save(source_path)
    print("saved", path, source_path)
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
