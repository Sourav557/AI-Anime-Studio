"""Right-hand activity dock for pipeline jobs and progress."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QProgressBar, QFrame)
from ui.theme.tokens import TOKENS


class ActivityItem(QFrame):
    canceled = Signal(object)

    def __init__(self, title: str, progress: int = 0, theme="dark", parent=None):
        super().__init__(parent)
        self.title = title
        self.theme_name = theme
        self.setObjectName("activityItem")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("activityTitle")
        self.lbl_title.setWordWrap(True)
        top_row.addWidget(self.lbl_title, 1)

        self.btn_cancel = QPushButton("✕")
        self.btn_cancel.setObjectName("cancelJob")
        self.btn_cancel.setFixedSize(24, 24)
        self.btn_cancel.setToolTip("Cancel")
        self.btn_cancel.setAccessibleName("Cancel")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setToolTip("Cancel this job")
        self.btn_cancel.clicked.connect(lambda: self.canceled.emit(self))
        top_row.addWidget(self.btn_cancel)
        layout.addLayout(top_row)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(progress)
        self.pbar.setTextVisible(False)
        self.pbar.setFixedHeight(3)
        self.pbar.setObjectName("jobProgress")
        layout.addWidget(self.pbar)

        self.pct = QLabel(f"{progress}%")
        self.pct.setObjectName("muted")
        layout.addWidget(self.pct, alignment=Qt.AlignRight)

        self.update_theme(theme)

    def set_progress(self, val: int):
        self.pbar.setValue(val)
        self.pct.setText(f"{val}%")

    def update_theme(self, theme: str):
        self.theme_name = theme
        # Styling lives in ui.theme.qss (objectNames); theme switch
        # reapplies the app stylesheet, nothing per-widget to redo.


class ActivityPanel(QWidget):
    collapseRequested = Signal()

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.setFixedWidth(280)
        self.setObjectName("activityPanel")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(14, 14, 14, 12)
        self.main_layout.setSpacing(10)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        self.title_lbl = QLabel("Activity")
        self.title_lbl.setObjectName("panelTitle")
        self.count_lbl = QLabel("0")
        self.count_lbl.setObjectName("pill")
        header_layout.addWidget(self.title_lbl)
        header_layout.addWidget(self.count_lbl)
        header_layout.addStretch()
        self.btn_collapse = QPushButton("›")
        self.btn_collapse.setObjectName("panelCollapse")
        self.btn_collapse.setFixedSize(22, 22)
        self.btn_collapse.setCursor(Qt.PointingHandCursor)
        self.btn_collapse.setToolTip("Hide activity panel")
        self.btn_collapse.clicked.connect(self.collapseRequested)
        header_layout.addWidget(self.btn_collapse)
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setObjectName("ghostBtn")
        self.btn_clear.clicked.connect(self.clear_feed)
        header_layout.addWidget(self.btn_clear)
        self.main_layout.addLayout(header_layout)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.feed_layout = QVBoxLayout(self.container)
        self.feed_layout.setContentsMargins(0, 0, 0, 0)
        self.feed_layout.setSpacing(8)
        self.feed_layout.addStretch()

        self.empty = QLabel("No activity yet.\nRun a pipeline step to see progress here.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.main_layout.addWidget(self.empty, 1)

        self.scroll.setWidget(self.container)
        self.main_layout.addWidget(self.scroll, 1)

        self.update_theme(theme)
        self._sync_empty()

    def update_theme(self, theme: str):
        self.theme_name = theme
        # Styling lives in ui.theme.qss (objectNames); theme switch
        # reapplies the app stylesheet, nothing per-widget to redo.
        for i in range(self.feed_layout.count() - 1):
            item = self.feed_layout.itemAt(i).widget()
            if isinstance(item, ActivityItem):
                item.update_theme(theme)

    def _items(self):
        return [self.feed_layout.itemAt(i).widget()
                for i in range(self.feed_layout.count() - 1)
                if isinstance(self.feed_layout.itemAt(i).widget(), ActivityItem)]

    def _sync_empty(self):
        count = len(self._items())
        self.count_lbl.setText(str(count))
        self.empty.setVisible(count == 0)
        self.scroll.setVisible(count > 0)

    def add_activity(self, title: str, progress: int = 0) -> ActivityItem:
        item = ActivityItem(title, progress, theme=self.theme_name)
        item.canceled.connect(self.remove_activity)
        self.feed_layout.insertWidget(self.feed_layout.count() - 1, item)
        self._sync_empty()
        return item

    def remove_activity(self, item):
        item.setParent(None)
        item.deleteLater()
        self._sync_empty()

    def clear_feed(self):
        while self.feed_layout.count() > 1:
            item = self.feed_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._sync_empty()
