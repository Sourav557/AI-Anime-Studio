"""Keyboard focus traversal evidence for the Edit workspace."""
from __future__ import annotations

import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ANIME_NO_RECOVERY_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from main import MainWindow


def main() -> int:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    window.init_main_editor()
    window.resize(1280, 800)
    window.switch_tab(8)
    app.processEvents()
    page = window.page_timeline
    page.setFocus()
    app.processEvents()

    visited = []
    for _ in range(40):
        QTest.keyClick(window, Qt.Key_Tab)
        app.processEvents()
        widget = app.focusWidget()
        if widget is None:
            visited.append({"class": "None"})
            continue
        visited.append({
            "class": widget.__class__.__name__,
            "object": widget.objectName(),
            "accessible": widget.accessibleName(),
            "text": (widget.text() if hasattr(widget, "text") else ""),
            "tooltip": widget.toolTip(),
        })
    unique = []
    seen = set()
    for row in visited:
        key = (row["class"], row["object"], row["accessible"],
               row.get("text", ""), row.get("tooltip", ""))
        if key not in seen:
            seen.add(key)
            unique.append(row)
    report = {
        "steps": len(visited),
        "unique_focus_targets": len(unique),
        "targets": unique,
        "unnamed_targets": sum(
            1 for row in unique
            if not any(row.get(field) for field in (
                "accessible", "object", "text", "tooltip"))),
    }
    os.makedirs("acceptance", exist_ok=True)
    with open("acceptance/ui_keyboard.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2)[:1200])
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
