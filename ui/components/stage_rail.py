"""Stage Rail sidebar using design system tokens for theme-aware colors, left accent border indicator, and thin progress bars."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar, QHBoxLayout, QSizePolicy
from ui.theme.tokens import TOKENS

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

STATUS_COLORS = {
    "idle":     "text_secondary",
    "approved": "success",
    "outdated": "accent",
    "failed":   "danger",
}

class StageRailItem(QWidget):
    def __init__(self, label, tab_index, show_progress=False, theme="dark", parent=None):
        super().__init__(parent)
        self.tab_index = tab_index
        self.show_prog = show_progress
        self.selected = False
        self.status = "idle"
        self.theme_name = theme

        self.setObjectName("stageRailItem")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(50 if show_progress else 38)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 4, 8, 4)
        self._layout.setSpacing(2)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.dot = QLabel("●")
        self.dot.setFixedWidth(12)
        top_row.addWidget(self.dot)

        self.lbl = QLabel(label)
        top_row.addWidget(self.lbl)
        top_row.addStretch()

        self._layout.addLayout(top_row)

        if show_progress:
            self.pbar = QProgressBar()
            self.pbar.setRange(0, 100)
            self.pbar.setValue(0)
            self.pbar.setTextVisible(False)
            self.pbar.setFixedHeight(3)
            self._layout.addWidget(self.pbar)
        else:
            self.pbar = None

        self.update_theme(theme)
        self.set_selected(False)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        status_key = STATUS_COLORS.get(self.status, "text_secondary")
        dot_color = c.get(status_key, c["text_secondary"])
        self.dot.setStyleSheet(f"color: {dot_color}; font-size: 9px; background: transparent;")

        if self.selected:
            self.setStyleSheet(f"""
                QWidget#stageRailItem {{
                    background-color: {c["bg_elevated"]};
                    border-left: 3px solid {c["accent"]};
                    border-radius: 4px;
                }}
            """)
            self.lbl.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {c['text_primary']}; background: transparent;")
        else:
            self.setStyleSheet(f"""
                QWidget#stageRailItem {{
                    background-color: transparent;
                    border-left: 3px solid transparent;
                    border-radius: 4px;
                }}
                QWidget#stageRailItem:hover {{
                    background-color: {c["bg_elevated"]};
                }}
            """)
            self.lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {c['text_secondary']}; background: transparent;")

        if self.pbar:
            self.pbar.setStyleSheet(f"""
                QProgressBar {{
                    border: none;
                    border-radius: 1px;
                    background-color: {c["border"]};
                    min-height: 3px; max-height: 3px;
                }}
                QProgressBar::chunk {{
                    background-color: {c["accent"]};
                    border-radius: 1px;
                }}
            """)

    def set_status(self, status: str, progress: int = 0):
        self.status = status
        c = TOKENS["color"][self.theme_name]
        status_key = STATUS_COLORS.get(status, "text_secondary")
        dot_color = c.get(status_key, c["text_secondary"])
        self.dot.setStyleSheet(f"color: {dot_color}; font-size: 9px; background: transparent;")
        if self.pbar:
            self.pbar.setValue(progress)

    def set_selected(self, selected: bool):
        self.selected = selected
        self.update_theme(self.theme_name)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            parent_widget = self.parent()
            while parent_widget and not hasattr(parent_widget, "on_rail_click"):
                parent_widget = parent_widget.parent()
            if parent_widget:
                parent_widget.on_rail_click(self.tab_index)
        super().mousePressEvent(event)


class StageRail(QWidget):
    def __init__(self, on_navigate, theme="dark", parent=None):
        super().__init__(parent)
        self.on_navigate = on_navigate
        self.theme_name = theme
        self.items: dict = {}
        self.setFixedWidth(184)
        self.setObjectName("stageRail")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(8, 16, 8, 16)
        self.main_layout.setSpacing(4)

        self.monogram = QLabel("✦ Anime AI Studio")
        self.main_layout.addWidget(self.monogram)

        self.pipe_lbl = QLabel("PIPELINE")
        self.main_layout.addWidget(self.pipe_lbl)

        for label, _, tab_index in PIPELINE_ITEMS:
            item = StageRailItem(label, tab_index, show_progress=True, theme=theme)
            self.items[tab_index] = item
            self.main_layout.addWidget(item)

        sp = QWidget()
        sp.setFixedHeight(12)
        self.main_layout.addWidget(sp)

        self.tools_lbl = QLabel("TOOLS")
        self.main_layout.addWidget(self.tools_lbl)

        for label, tab_index in TOOL_ITEMS:
            item = StageRailItem(label, tab_index, show_progress=False, theme=theme)
            self.items[tab_index] = item
            self.main_layout.addWidget(item)

        self.main_layout.addStretch()
        self.update_theme(theme)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"QWidget#stageRail {{ background-color: {c['bg_surface']}; border-right: 1px solid {c['border']}; }}")
        self.monogram.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {c['accent']}; margin-bottom: 12px; padding-left: 4px; background: transparent;")
        self.pipe_lbl.setStyleSheet(f"font-size: 9px; font-weight: bold; color: {c['text_secondary']}; letter-spacing: 1.5px; margin-bottom: 4px; padding-left: 4px; background: transparent;")
        self.tools_lbl.setStyleSheet(f"font-size: 9px; font-weight: bold; color: {c['text_secondary']}; letter-spacing: 1.5px; margin-bottom: 4px; padding-left: 4px; background: transparent;")

        for item in self.items.values():
            item.update_theme(theme)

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
