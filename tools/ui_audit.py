"""Capture installed UI at audit sizes; no manual interaction."""
from __future__ import annotations

import argparse
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ANIME_NO_RECOVERY_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from main import MainWindow
from ui.theme.components import build_component_qss

SIZES = (1280, 1440, 1920)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--suffix", default="")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "consola.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                            "Fonts", name)
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)
    app.setFont(QFont("Segoe UI", 10))
    out = os.path.join("docs", "screenshots", "ui_audit")
    os.makedirs(out, exist_ok=True)
    for width in SIZES:
        window = MainWindow()
        app.setStyleSheet(build_component_qss(window.current_theme))
        window.current_theme = args.theme
        window.home_view.set_theme(args.theme)
        window.setMinimumSize(960, 640)
        window.resize(width, 800)
        window.show()
        app.processEvents()
        window.grab().save(os.path.join(
            out, f"home_{width}{args.suffix}.png"))

        window.init_main_editor()
        window.resize(width, 800)
        window.switch_tab(8)
        app.processEvents()
        window.grab().save(os.path.join(
            out, f"edit_{width}{args.suffix}.png"))
        window.close()
        app.processEvents()
    print(f"captured {len(SIZES) * 2} screenshots in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
