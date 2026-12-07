"""Left workspace rail: pipeline stages, tools and project summary."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar,
                               QFrame, QSizePolicy, QPushButton)
from ui.theme.tokens import TOKENS

PIPELINE_ITEMS = [
    ("Ingest", "Media & Import", 0),
    ("Script", "Narration & segments", 1),
    ("Voice", "Voice studio", 7),
    ("Assemble", "Timeline editor", 8),
    ("Export", "SEO & deliverables", 4),
]

TOOL_ITEMS = [
    ("Shorts", 2),
    ("Thumbnails", 3),
    ("Diagnostics", 5),
    ("Settings", 6),
]

STATUS_COLORS = {
    "idle": "muted",
    "approved": "success",
    "outdated": "accent",
    "failed": "danger",
}


class StageRailItem(QWidget):
    def __init__(self, label, subtitle, tab_index, show_progress=False, theme="dark", parent=None):
        super().__init__(parent)
        self.tab_index = tab_index
        self.show_prog = show_progress
        self.selected = False
        self.status = "idle"
        self.theme_name = theme

        self.setObjectName("stageRailItem")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(44 if show_progress else 34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(9, 6, 9, 4)
        self._layout.setSpacing(3)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(7)

        self.dot = QLabel("\u25cf")
        self.dot.setFixedWidth(10)
        top_row.addWidget(self.dot)

        self.lbl = QLabel(label)
        top_row.addWidget(self.lbl)
        top_row.addStretch()

        self.state_lbl = QLabel("")
        top_row.addWidget(self.state_lbl)
        self._layout.addLayout(top_row)

        if subtitle:
            self.sub = QLabel(subtitle)
            self.sub.hide()
            self.sub.setObjectName("railSub")
            self.sub.setContentsMargins(17, 0, 0, 0)
            self._layout.addWidget(self.sub)
        else:
            self.sub = None

        if show_progress:
            self.pbar = QProgressBar()
            self.pbar.setRange(0, 100)
            self.pbar.setValue(0)
            self.pbar.setTextVisible(False)
            self.pbar.setFixedHeight(2)
            self._layout.addWidget(self.pbar)
        else:
            self.pbar = None

        self.update_theme(theme)
        self.set_selected(False)
        self.set_status("idle", 0)

    def _alive(self):
        try:
            from shiboken6 import isValid
            return isValid(self) and isValid(self.dot) and isValid(self.lbl)
        except Exception:
            return True

    def update_theme(self, theme: str):
        if not self._alive():
            return
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])
        status_key = STATUS_COLORS.get(self.status, "muted")
        dot_color = t.get(status_key, t["muted"])
        self.dot.setStyleSheet(f"color: {dot_color}; font-size: 7px; background: transparent;")

        if self.selected:
            self.setStyleSheet(f"""
                QWidget#stageRailItem {{
                    background-color: {t["card_hover"]};
                    border-left: 2px solid {t["accent"]};
                    border-radius: 6px;
                }}
            """)
            self.lbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {t['text']}; background: transparent;")
        else:
            self.setStyleSheet(f"""
                QWidget#stageRailItem {{
                    background-color: transparent;
                    border-left: 2px solid transparent;
                    border-radius: 6px;
                }}
                QWidget#stageRailItem:hover {{ background-color: {t["card"]}; }}
            """)
            self.lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {t['muted']}; background: transparent;")

        if self.sub:
            self.sub.setStyleSheet(f"font-size: 11px; color: {t['muted']}; background: transparent;")
        self.state_lbl.setStyleSheet(f"font-size: 10px; color: {t['muted']}; background: transparent;")

        if self.pbar:
            self.pbar.setStyleSheet(f"""
                QProgressBar {{
                    border: none; border-radius: 1px;
                    background-color: {t["border"]}; min-height: 2px; max-height: 2px;
                }}
                QProgressBar::chunk {{ background-color: {t["accent"]}; border-radius: 1px; }}
            """)

    def set_status(self, status: str, progress: int = 0):
        if not self._alive():
            return
        self.status = status
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        status_key = STATUS_COLORS.get(status, "muted")
        self.dot.setStyleSheet(f"color: {t.get(status_key, t['muted'])}; font-size: 7px; background: transparent;")
        if self.pbar:
            self.pbar.setValue(progress)
            self.pbar.setVisible(status != "idle" or progress > 0)
        labels = {"approved": "done", "outdated": "stale", "failed": "error", "idle": ""}
        self.state_lbl.setText(labels.get(status, ""))

    def set_selected(self, selected: bool):
        if not self._alive():
            return
        self.selected = selected
        self.update_theme(self.theme_name)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            parent = self.parent()
            while parent and not hasattr(parent, "on_rail_click"):
                parent = parent.parent()
            if parent:
                parent.on_rail_click(self.tab_index)
        super().mousePressEvent(event)


class StageRail(QWidget):
    collapseRequested = Signal()

    def __init__(self, on_navigate, theme="dark", parent=None):
        super().__init__(parent)
        self.on_navigate = on_navigate
        self.theme_name = theme
        self.items: dict = {}
        self.setFixedWidth(184)
        self.setObjectName("stageRail")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(12, 16, 12, 12)
        self.main_layout.setSpacing(4)

        pipe_row = QHBoxLayout()
        pipe_row.setContentsMargins(0, 0, 0, 0)
        pipe_row.setSpacing(2)
        self.pipe_lbl = QLabel("PIPELINE")
        pipe_row.addWidget(self.pipe_lbl)
        pipe_row.addStretch()
        self.btn_collapse = QPushButton("\u2039")
        self.btn_collapse.setObjectName("panelCollapse")
        self.btn_collapse.setFixedSize(22, 22)
        self.btn_collapse.setCursor(Qt.PointingHandCursor)
        self.btn_collapse.setToolTip("Hide pipeline panel")
        self.btn_collapse.clicked.connect(self.collapseRequested)
        pipe_row.addWidget(self.btn_collapse)
        self.main_layout.addLayout(pipe_row)

        for label, subtitle, tab_index in PIPELINE_ITEMS:
            item = StageRailItem(label, subtitle, tab_index, show_progress=True, theme=theme)
            self.items[tab_index] = item
            self.main_layout.addWidget(item)

        self.main_layout.addSpacing(10)
        self.tools_lbl = QLabel("TOOLS")
        self.main_layout.addWidget(self.tools_lbl)

        for label, tab_index in TOOL_ITEMS:
            item = StageRailItem(label, "", tab_index, show_progress=False, theme=theme)
            self.items[tab_index] = item
            self.main_layout.addWidget(item)

        self.main_layout.addStretch()

        self.project_card = QFrame()
        self.project_card.setObjectName("railCard")
        card_layout = QVBoxLayout(self.project_card)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(2)
        self.card_title = QLabel("PROJECT")
        self.project_meta = QLabel("No source imported")
        self.project_stats = QLabel("0 segments")
        card_layout.addWidget(self.card_title)
        card_layout.addWidget(self.project_meta)
        card_layout.addWidget(self.project_stats)
        self.main_layout.addWidget(self.project_card)

        self.update_theme(theme)

    def update_theme(self, theme: str):
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])

        self.setStyleSheet(f"""
            QWidget#stageRail {{
                background-color: {t["panel"]};
                border-right: 1px solid {t["border"]};
            }}
            QLabel#railSub {{ color: {t["muted"]}; }}
        """)
        self.pipe_lbl.setStyleSheet(
            f"font-size: 9px; font-weight: 700; color: {t['muted']}; letter-spacing: 1.4px; margin-top: 4px; padding-left: 4px; background: transparent;")
        self.btn_collapse.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none; color: {t["muted"]};
                font-size: 15px; padding: 0; border-radius: 4px;
            }}
            QPushButton:hover {{ color: {t["accent"]}; background: {t["card_hover"]}; }}
        """)
        self.tools_lbl.setStyleSheet(
            f"font-size: 9px; font-weight: 700; color: {t['muted']}; letter-spacing: 1.4px; margin-top: 4px; padding-left: 4px; background: transparent;")
        self.project_card.setStyleSheet(f"""
            QFrame#railCard {{
                background-color: {t["card"]};
                border: 1px solid {t["border"]};
                border-radius: 8px;
            }}
        """)
        self.card_title.setStyleSheet(
            f"font-size: 8px; font-weight: 700; color: {t['muted']}; letter-spacing: 1.2px; background: transparent;")
        self.project_meta.setStyleSheet(f"font-size: 11px; color: {t['text']}; background: transparent;")
        self.project_stats.setStyleSheet(f"font-size: 11px; color: {t['muted']}; background: transparent;")

        for item in self.items.values():
            item.update_theme(theme)

    def set_project_summary(self, meta: str, stats: str):
        try:
            from shiboken6 import isValid
            if not (isValid(self) and isValid(self.project_meta)
                    and isValid(self.project_stats)):
                return
        except Exception:
            pass
        self.project_meta.setText(meta)
        self.project_stats.setText(stats)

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

