"""Activity Panel widget showing live feed of background jobs, progress, and cancel buttons."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QProgressBar

class ActivityItem(QWidget):
    canceled = Signal(object)

    def __init__(self, title: str, progress: int = 0, parent=None):
        super().__init__(parent)
        self.title = title
        self.setObjectName("activityItem")
        self.setStyleSheet("""
            QWidget#activityItem {
                background-color: #313244;
                border: 1px solid #45475A;
                border-radius: 8px;
                padding: 8px;
                margin-bottom: 8px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("font-size: 12px; font-weight: bold; color: #CDD6F4; background: transparent;")
        top_row.addWidget(self.lbl_title)
        top_row.addStretch()

        self.btn_cancel = QPushButton("✕")
        self.btn_cancel.setFixedSize(20, 20)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #F38BA8;
                border: none;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #45475A;
                border-radius: 4px;
            }
        """)
        self.btn_cancel.clicked.connect(lambda: self.canceled.emit(self))
        top_row.addWidget(self.btn_cancel)
        layout.addLayout(top_row)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(progress)
        self.pbar.setTextVisible(False)
        self.pbar.setFixedHeight(6)
        self.pbar.setStyleSheet("""
            QProgressBar {
                border: none;
                background-color: #1E1E2E;
                border-radius: 3px;
                min-height: 6px; max-height: 6px;
            }
            QProgressBar::chunk {
                background-color: #89B4FA;
                border-radius: 3px;
            }
        """)
        layout.addWidget(self.pbar)


class ActivityPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(260)
        self.setObjectName("activityPanel")
        self.setStyleSheet("QWidget#activityPanel { background-color: #181825; border-left: 1px solid #313244; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.setSpacing(12)

        header_layout = QHBoxLayout()
        title = QLabel("Activity Feed")
        title.setStyleSheet("font-size: 13px; font-weight: bold; color: #CDD6F4;")
        header_layout.addWidget(title)
        header_layout.addStretch()

        btn_clear = QPushButton("Clear")
        btn_clear.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A6ADC8;
                border: none;
                font-size: 11px;
            }
            QPushButton:hover { color: #89B4FA; }
        """)
        btn_clear.clicked.connect(self.clear_feed)
        header_layout.addWidget(btn_clear)
        layout.addLayout(header_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        self.feed_layout = QVBoxLayout(self.container)
        self.feed_layout.setContentsMargins(0, 0, 0, 0)
        self.feed_layout.setSpacing(8)
        self.feed_layout.addStretch()

        scroll.setWidget(self.container)
        layout.addWidget(scroll)

        # Populate with initial fake data as requested
        self.add_activity("Detected 42 scenes", 100)
        self.add_activity("Generating voice 7/30", 45)

    def add_activity(self, title: str, progress: int = 0):
        item = ActivityItem(title, progress)
        item.canceled.connect(self.remove_activity)
        self.feed_layout.insertWidget(self.feed_layout.count() - 1, item)

    def remove_activity(self, item):
        item.setParent(None)
        item.deleteLater()

    def clear_feed(self):
        while self.feed_layout.count() > 1:
            item = self.feed_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
