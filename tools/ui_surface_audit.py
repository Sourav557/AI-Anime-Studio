"""Capture non-editor workspaces for the UI-5 audit."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ANIME_NO_RECOVERY_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from main import MainWindow
from ui.theme.components import build_component_qss

SURFACES = ((0, "media"), (1, "script"), (2, "shorts"),
            (3, "thumbnails"), (4, "deliver"), (5, "diagnostics"),
            (6, "settings"), (7, "voice"))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    for name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)
    app.setFont(QFont("Segoe UI", 10))
    out = os.path.join("docs", "screenshots", "ui_audit")
    os.makedirs(out, exist_ok=True)
    window = MainWindow()
    app.setStyleSheet(build_component_qss(window.current_theme))
    window.show()
    window.init_main_editor()
    window.resize(1280, 800)
    for index, name in SURFACES:
        window.switch_tab(index)
        app.processEvents()
        window.grab().save(os.path.join(out, f"{name}_1280.png"))
    print(f"captured {len(SURFACES)} surfaces")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
