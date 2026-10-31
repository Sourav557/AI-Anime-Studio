"""Script import mapping dialog."""
from typing import List, Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QComboBox, QHeaderView,
)

from core.project import Project, Segment
from core.script_import import ScriptBlock, auto_assign
from ui.theme.tokens import TOKENS


class ScriptImportDialog(QDialog):
    def __init__(
        self,
        project: Project,
        blocks: Sequence[ScriptBlock],
        theme="dark",
        parent=None,
    ):
        super().__init__(parent)
        self.project = project
        self.blocks = list(blocks)
        self.assignments: List[Optional[int]] = auto_assign(self.blocks, project.segments)
        self.setWindowTitle("Import script")
        self.resize(980, 650)
        self._build()
        self._apply_theme(theme)
        self._populate()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)
        title = QLabel("Map your script to detected segments")
        title.setObjectName("sectionTitle")
        root.addWidget(title)
        hint = QLabel(
            "Auto-arranged by timestamp for video, otherwise by order. "
            "Change any assignment before applying.")
        hint.setObjectName("fieldHint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["#", "Time", "Script", "Assign to"])
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        root.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.btn_auto = QPushButton("Auto arrange")
        self.btn_auto.clicked.connect(self._auto)
        actions.addWidget(self.btn_auto)
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        apply_btn = QPushButton("Apply script")
        apply_btn.setObjectName("primaryBtn")
        apply_btn.clicked.connect(self.accept)
        actions.addWidget(apply_btn)
        root.addLayout(actions)

    def _apply_theme(self, theme):
        t = TOKENS.get(theme, TOKENS["dark"])
        self.setStyleSheet(f"""
            QDialog {{ background: {t['background']}; color: {t['text']}; }}
            QLabel {{ color: {t['text']}; background: transparent; }}
            QLabel#fieldHint {{ color: {t['muted']}; }}
            QTableWidget {{
                background: {t['card']}; color: {t['text']};
                border: 1px solid {t['border']}; gridline-color: {t['border']};
            }}
            QHeaderView::section {{
                background: {t['panel']}; color: {t['muted']};
                border: none; padding: 5px;
            }}
            QComboBox {{
                background: {t['panel']}; color: {t['text']};
                border: 1px solid {t['border']}; padding: 3px;
            }}
        """)

    def _segment_label(self, segment: Segment) -> str:
        source = segment.source_label or segment.visual.file or "Source"
        if segment.visual.type == "clip":
            return f"#{segment.id} · {source} · {segment.visual.start:.1f}s"
        return f"#{segment.id} · {source}"

    def _populate(self):
        self.table.setRowCount(len(self.blocks))
        for row, block in enumerate(self.blocks):
            self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
            time_text = ""
            if block.start is not None and block.end is not None:
                time_text = f"{block.start:.1f}–{block.end:.1f}s"
            self.table.setItem(row, 1, QTableWidgetItem(time_text))
            text = QTableWidgetItem(block.text)
            text.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(row, 2, text)
            combo = QComboBox()
            combo.addItem("Unassigned", None)
            for index, segment in enumerate(self.project.segments):
                combo.addItem(self._segment_label(segment), index)
            assigned = self.assignments[row]
            if assigned is not None:
                combo.setCurrentIndex(combo.findData(assigned))
            self.table.setCellWidget(row, 3, combo)

    def _auto(self):
        self.assignments = auto_assign(self.blocks, self.project.segments)
        for row, assigned in enumerate(self.assignments):
            combo = self.table.cellWidget(row, 3)
            if combo is not None and assigned is not None:
                combo.setCurrentIndex(combo.findData(assigned))

    def values(self) -> List[Optional[int]]:
        result = []
        for row in range(self.table.rowCount()):
            combo = self.table.cellWidget(row, 3)
            result.append(combo.currentData() if combo is not None else None)
        return result
