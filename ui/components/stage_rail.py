"""Stage Rail sidebar with two groups (Pipeline + Tools), status dots, and progress bars."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QProgressBar, QHBoxLayout, QSizePolicy

PIPELINE_ITEMS = [
    ("Ingest", "Media & Import", 0),
    ("Script", "Script & Segments", 1),
    ("Export", "SEO & Export", 4),
]

TOOL_ITEMS = [
    ("Shorts", 2),
    ("Thumbnails", 3),
    ("Diagnostics", 5),
    ("Settings", 6),
]

STATUS_STYLES = {
    "idle":     "#585B70",
    "approved": "#A6E3A1",
    "outdated": "#F9E2AF",
    "failed":   "#F38BA8",
}

class StageRailItem(QWidget):
    def __init__(self, label, tab_index, show_progress=False, parent=None):
        super().__init__(parent)
        self.tab_index = tab_index
        self.selected = False
        self.status = "idle"

        self.setObjectName("stageRailItem")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(60 if show_progress else 42)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 6, 10, 6)
        self._layout.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        self.dot = QLabel("●")
        self.dot.setFixedWidth(14)
        self.dot.setStyleSheet(f"color: {STATUS_STYLES['idle']}; font-size: 10px;")
        top_row.addWidget(self.dot)

        self.lbl = QLabel(label)
        self.lbl.setStyleSheet("font-size: 13px; font-weight: 600; color: #BAC2DE;")
        top_row.addWidget(self.lbl)
        top_row.addStretch()

        self._layout.addLayout(top_row)

        if show_progress:
            self.pbar = QProgressBar()
            self.pbar.setRange(0, 100)
            self.pbar.setValue(0)
            self.pbar.setTextVisible(False)
            self.pbar.setFixedHeight(4)
            self.pbar.setStyleSheet("""
                QProgressBar {
                    border: none;
                    border-radius: 2px;
                    background-color: #313244;
                    min-height: 4px; max-height: 4px;
                    margin-top: 2px;
                }
                QProgressBar::chunk {
                    background-color: #89B4FA;
                    border-radius: 2px;
                }
            """)
            self._layout.addWidget(self.pbar)
        else:
            self.pbar = None

            self._label_sub = QLabel("")
            self._label_sub.setStyleSheet("font-size: 10px; color: #585B70;")
            self._label_sub.setVisible(False)
            self._layout.addWidget(self._label_sub)

        self.set_selected(False)

    def set_status(self, status: str, progress: int = 0):
        self.status = status
        color = STATUS_STYLES.get(status, STATUS_STYLES["idle"])
        self.dot.setStyleSheet(f"color: {color}; font-size: 10px;")
        if self.pbar and status == "outdated":
            self.pbar.setValue(progress)

    def set_selected(self, selected: bool):
        self.selected = selected
        if selected:
            self.setStyleSheet("QWidget#stageRailItem { background-color: #313244; border-radius: 8px; }")
            self.lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #89B4FA;")
        else:
            self.setStyleSheet("QWidget#stageRailItem { background-color: transparent; border-radius: 8px; }")
            self.lbl.setStyleSheet("font-size: 13px; font-weight: 600; color: #BAC2DE;")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.parent().parent().on_rail_click(self.tab_index)
        super().mousePressEvent(event)


class StageRail(QWidget):
    def __init__(self, on_navigate, parent=None):
        super().__init__(parent)
        self.on_navigate = on_navigate
        self.items: dict = {}
        self.setFixedWidth(184)
        self.setObjectName("stageRail")
        self.setStyleSheet("QWidget#stageRail { background-color: #181825; border-right: 1px solid #313244; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 20, 8, 20)
        layout.setSpacing(0)

        monogram = QLabel("✦ Anime AI Studio")
        monogram.setStyleSheet("font-size: 12px; font-weight: bold; color: #89B4FA; margin-bottom: 20px; padding-left: 4px;")
        layout.addWidget(monogram)

        # Pipeline group
        pipe_lbl = QLabel("PIPELINE")
        pipe_lbl.setStyleSheet("font-size: 10px; font-weight: bold; color: #585B70; letter-spacing: 1.5px; margin-bottom: 6px; padding-left: 4px;")
        layout.addWidget(pipe_lbl)

        for label, _, tab_index in PIPELINE_ITEMS:
            item = StageRailItem(label, tab_index, show_progress=True)
            self.items[tab_index] = item
            layout.addWidget(item)

        sp = QWidget()
        sp.setFixedHeight(16)
        layout.addWidget(sp)

        # Tools group
        tools_lbl = QLabel("TOOLS")
        tools_lbl.setStyleSheet("font-size: 10px; font-weight: bold; color: #585B70; letter-spacing: 1.5px; margin-bottom: 6px; padding-left: 4px;")
        layout.addWidget(tools_lbl)

        for label, tab_index in TOOL_ITEMS:
            item = StageRailItem(label, tab_index, show_progress=False)
            self.items[tab_index] = item
            layout.addWidget(item)

        layout.addStretch()

    def on_rail_click(self, tab_index: int):
        for item in self.items.values():
            item.set_selected(False)
        if tab_index in self.items:
            self.items[tab_index].set_selected(True)
        self.on_navigate(tab_index)

    def set_current(self, tab_index: int):
        for item in self.items.values():
            item.set_selected(False)
        if tab_index in self.items:
            self.items[tab_index].set_selected(True)
