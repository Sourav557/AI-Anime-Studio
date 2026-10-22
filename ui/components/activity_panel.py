"""Activity Panel widget with correct text_primary/text_secondary tokens and theme-aware progress bar empty track."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QProgressBar
from ui.theme.tokens import TOKENS

class ActivityItem(QWidget):
    canceled = Signal(object)

    def __init__(self, title: str, progress: int = 0, theme="dark", parent=None):
        super().__init__(parent)
        self.title = title
        self.theme_name = theme
        self.setObjectName("activityItem")

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(10, 8, 10, 8)
        self.layout.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.lbl_title = QLabel(title)
        top_row.addWidget(self.lbl_title)
        top_row.addStretch()

        self.btn_cancel = QPushButton("✕")
        self.btn_cancel.setFixedSize(18, 18)
        self.btn_cancel.clicked.connect(lambda: self.canceled.emit(self))
        top_row.addWidget(self.btn_cancel)
        self.layout.addLayout(top_row)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(progress)
        self.pbar.setTextVisible(False)
        self.pbar.setFixedHeight(4)
        self.layout.addWidget(self.pbar)

        self.update_theme(theme)

    def set_progress(self, val: int):
        self.pbar.setValue(val)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]
        track_bg = c["bg_base"] if theme == "dark" else "#E5E7EB"

        self.setStyleSheet(f"""
            QWidget#activityItem {{
                background-color: {c["bg_elevated"]};
                border: 1px solid {c["border"]};
                border-radius: 6px;
                margin-bottom: 6px;
            }}
        """)
        self.lbl_title.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {c['text_primary']}; background: transparent;")
        self.btn_cancel.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {c['danger']};
                border: none;
                font-weight: bold;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background-color: {c['border']};
                border-radius: 3px;
            }}
        """)
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                border: none;
                background-color: {track_bg};
                border-radius: 2px;
                min-height: 4px; max-height: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {c['accent']};
                border-radius: 2px;
            }}
        """)


class ActivityPanel(QWidget):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.setFixedWidth(250)
        self.setObjectName("activityPanel")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 12, 10, 12)
        self.main_layout.setSpacing(8)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        self.title_lbl = QLabel("Activity Feed")
        header_layout.addWidget(self.title_lbl)
        header_layout.addStretch()

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear_feed)
        header_layout.addWidget(self.btn_clear)
        self.main_layout.addLayout(header_layout)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)

        self.container = QWidget()
        self.feed_layout = QVBoxLayout(self.container)
        self.feed_layout.setContentsMargins(0, 0, 0, 0)
        self.feed_layout.setSpacing(6)
        self.feed_layout.addStretch()

        self.scroll.setWidget(self.container)
        self.main_layout.addWidget(self.scroll)

        self.update_theme(theme)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"QWidget#activityPanel {{ background-color: {c['bg_surface']}; border-left: 1px solid {c['border']}; }}")
        self.title_lbl.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {c['text_primary']}; background: transparent;")
        self.btn_clear.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {c['text_secondary']};
                border: none;
                font-size: 11px;
            }}
            QPushButton:hover {{ color: {c['accent']}; }}
        """)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.container.setStyleSheet("background: transparent;")

        for i in range(self.feed_layout.count() - 1):
            item = self.feed_layout.itemAt(i).widget()
            if isinstance(item, ActivityItem):
                item.update_theme(theme)

    def add_activity(self, title: str, progress: int = 0) -> ActivityItem:
        item = ActivityItem(title, progress, theme=self.theme_name)
        item.canceled.connect(self.remove_activity)
        self.feed_layout.insertWidget(self.feed_layout.count() - 1, item)
        return item

    def remove_activity(self, item):
        item.setParent(None)
        item.deleteLater()

    def clear_feed(self):
        while self.feed_layout.count() > 1:
            item = self.feed_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
