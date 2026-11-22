"""Open a project directly in the editor for manual review."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

import main
from core.project import load_project


def run(path: str) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    window = main.MainWindow()
    window.project = load_project(path)
    window.project_path = os.path.abspath(path)
    window.show()
    window.transition_to_main_editor()
    window.switch_tab(8)
    return app.exec()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python tools/open_project.py <project.json>")
    raise SystemExit(run(sys.argv[1]))
