import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QGraphicsDropShadowEffect, QLineEdit
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QFont, QDragEnterEvent, QDropEvent
from ui.theme.tokens import TOKENS, get_stylesheet

class HomeView(QWidget):
    newProjectClicked = Signal()
    openProjectClicked = Signal()
    settingsClicked = Signal()
    projectSelected = Signal(str)
    filesDropped = Signal(list)

    def __init__(self, recent_projects=None, theme_name="dark", parent=None):
        super().__init__(parent)
        self.recent_projects = recent_projects or []
        self.theme_name = theme_name
        self.setAcceptDrops(True)
        self.init_ui()

    def set_theme(self, theme_name):
        self.theme_name = theme_name
        self.setStyleSheet(get_stylesheet(theme_name))

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.toLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()

    def init_ui(self):
        self.setStyleSheet(get_stylesheet(self.theme_name))
        t = TOKENS[self.theme_name]

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Column: Hero & Actions
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(60, 40, 40, 40)
        left_layout.setSpacing(20)

        # Logo & Product Name
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(14)
        logo_badge = QLabel("⚡")
        logo_badge.setFixedSize(48, 48)
        logo_badge.setAlignment(Qt.AlignCenter)
        logo_badge.setStyleSheet(f"font-size: 24px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['accent']}, stop:1 {t['accent_2']}); border-radius: 12px; color: white;")
        brand_layout.addWidget(logo_badge)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(2)
        title_label = QLabel("Anime AI Studio")
        title_label.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {t['text']};")
        edition_label = QLabel("PRO ENTERPRISE EDITION")
        edition_label.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {t['muted']}; letter-spacing: 2px;")
        title_layout.addWidget(title_label)
        title_layout.addWidget(edition_label)
        brand_layout.addLayout(title_layout)
        brand_layout.addStretch()
        left_layout.addLayout(brand_layout)

        # Headline & Subtext
        headline = QLabel("Turn chapters and footage into finished recaps")
        headline.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {t['text']}; margin-top: 10px;")
        subtext = QLabel("Select project type, drop source files, or open recent workspace.")
        subtext.setStyleSheet(f"font-size: 13px; color: {t['muted']};")
        left_layout.addWidget(headline)
        left_layout.addWidget(subtext)

        # 3 Project Type Cards Row
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(12)
        for ptype in ["Video Recap", "Comic Recap", "Shorts 9:16"]:
            card = QPushButton(ptype)
            card.setObjectName("secondaryBtn")
            card.setCheckable(True)
            cards_layout.addWidget(card)
        left_layout.addLayout(cards_layout)

        # Primary & Secondary Action Buttons
        actions_layout = QHBoxLayout()
        self.btn_new = QPushButton("New Project")
        self.btn_new.setObjectName("primaryBtn")
        self.btn_new.clicked.connect(self.newProjectClicked.emit)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(124, 92, 255, 60))
        shadow.setOffset(0, 4)
        self.btn_new.setGraphicsEffect(shadow)

        self.btn_open = QPushButton("Open Project...")
        self.btn_open.setObjectName("secondaryBtn")
        self.btn_open.clicked.connect(self.openProjectClicked.emit)

        actions_layout.addWidget(self.btn_new)
        actions_layout.addWidget(self.btn_open)
        left_layout.addLayout(actions_layout)

        # Drag-and-drop Zone
        drop_frame = QFrame()
        drop_frame.setStyleSheet(f"background-color: {t['card']}; border: 2px dashed {t['border']}; border-radius: 12px; padding: 20px;")
        drop_layout = QVBoxLayout(drop_frame)
        drop_label = QLabel("Drop a video, images, PDF or folder here to start")
        drop_label.setAlignment(Qt.AlignCenter)
        drop_label.setStyleSheet(f"color: {t['muted']}; background: transparent;")
        drop_layout.addWidget(drop_label)
        left_layout.addWidget(drop_frame)

        # Small Links
        links_layout = QHBoxLayout()
        self.btn_settings = QPushButton("Settings & API Keys")
        self.btn_settings.setObjectName("secondaryBtn")
        self.btn_settings.clicked.connect(self.settingsClicked.emit)
        links_layout.addWidget(self.btn_settings)
        links_layout.addStretch()
        left_layout.addLayout(links_layout)

        left_layout.addStretch()
        main_layout.addWidget(left_widget, stretch=1)

        # Right Column: Recent Projects Panel
        right_widget = QFrame()
        right_widget.setObjectName("panelFrame")
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(40, 40, 40, 40)
        right_layout.setSpacing(16)

        recent_title = QLabel("Recent projects")
        recent_title.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {t['text']};")
        right_layout.addWidget(recent_title)

        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(lambda item: self.projectSelected.emit(item.data(Qt.UserRole)))
        right_layout.addWidget(self.recent_list)

        self.populate_recent()

        # Readiness Line at bottom
        readiness_lbl = QLabel("● Ready")
        readiness_lbl.setStyleSheet(f"font-size: 12px; color: {t['success']}; font-weight: 600;")
        right_layout.addWidget(readiness_lbl)

        main_layout.addWidget(right_widget, stretch=1)

    def populate_recent(self):
        self.recent_list.clear()
        projects = self.recent_projects
        if os.path.exists("project.json"):
            projects = ["project.json"] + [p for p in projects if p != "project.json"]

        if not projects:
            item = QListWidgetItem("No recent projects")
            item.setFlags(Qt.NoItemFlags)
            self.recent_list.addItem(item)
            return

        for p in projects:
            if os.path.exists(p):
                name = os.path.basename(os.path.dirname(os.path.abspath(p))) or "Project"
                item = QListWidgetItem(f"🎬  {name} — {p}")
                item.setData(Qt.UserRole, p)
                self.recent_list.addItem(item)
