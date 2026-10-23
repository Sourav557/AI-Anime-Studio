import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QColor, QFont

class HomeView(QWidget):
    newProjectClicked = Signal()
    openProjectClicked = Signal()
    settingsClicked = Signal()
    projectSelected = Signal(str)

    def __init__(self, recent_projects=None, parent=None):
        super().__init__(parent)
        self.recent_projects = recent_projects or []
        self.init_ui()

    def init_ui(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #121212;
                color: #e0e0e0;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }
            QPushButton {
                background-color: #2a2a2a;
                border: 1px solid #3a3a3a;
                border-radius: 6px;
                padding: 10px 20px;
                color: #ffffff;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #383838;
                border-color: #007acc;
            }
            QPushButton#primaryBtn {
                background-color: #6E56F8;
                border: none;
            }
            QPushButton#primaryBtn:hover {
                background-color: #7c65ff;
            }
            QListWidget {
                background-color: #1a1a1a;
                border: 1px solid #2a2a2a;
                border-radius: 6px;
                padding: 6px;
            }
            QListWidget::item {
                background-color: #222222;
                border-radius: 4px;
                margin: 4px 0px;
                padding: 10px;
                color: #dddddd;
            }
            QListWidget::item:hover {
                background-color: #2c2c2c;
                color: #ffffff;
            }
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Column: Branding, Hero & Actions
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(60, 60, 40, 60)
        left_layout.setSpacing(24)

        # Logo & App Title
        logo_layout = QHBoxLayout()
        logo_icon = QLabel("⚡")
        logo_icon.setStyleSheet("font-size: 32px; background: transparent;")
        logo_layout.addWidget(logo_icon)

        title_label = QLabel("ANIME AI STUDIO")
        title_label.setStyleSheet("font-size: 24px; font-weight: 800; letter-spacing: 1px; color: #ffffff; background: transparent;")
        logo_layout.addWidget(title_label)
        logo_layout.addStretch()
        left_layout.addLayout(logo_layout)

        # Subtitle / Pitch
        subtitle = QLabel("Transform source material into commercial narrated anime and webtoon recaps with cutting-edge AI.")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 14px; color: #aaaaaa; background: transparent; line-height: 1.4;")
        left_layout.addWidget(subtitle)

        left_layout.addSpacing(10)

        # Action Buttons
        self.btn_new = QPushButton("✨ New Project")
        self.btn_new.setObjectName("primaryBtn")
        self.btn_new.setMinimumHeight(44)
        self.btn_new.clicked.connect(self.newProjectClicked.emit)
        left_layout.addWidget(self.btn_new)

        self.btn_open = QPushButton("📂 Open Existing Project...")
        self.btn_open.setMinimumHeight(40)
        self.btn_open.clicked.connect(self.openProjectClicked.emit)
        left_layout.addWidget(self.btn_open)

        self.btn_settings = QPushButton("⚙️ Settings & API Keys")
        self.btn_settings.setMinimumHeight(40)
        self.btn_settings.clicked.connect(self.settingsClicked.emit)
        left_layout.addWidget(self.btn_settings)

        left_layout.addStretch()

        footer_label = QLabel("v1.0.0 Professional Edition • Powered by PySide6 & AI")
        footer_label.setStyleSheet("font-size: 11px; color: #666666; background: transparent;")
        left_layout.addWidget(footer_label)

        main_layout.addWidget(left_widget, stretch=1)

        # Right Column: Recent Projects & Visual Hero Banner
        right_widget = QWidget()
        right_widget.setStyleSheet("background-color: #161616; border-left: 1px solid #222222;")
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(40, 60, 60, 60)
        right_layout.setSpacing(20)

        recent_title = QLabel("Recent Projects")
        recent_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff; background: transparent;")
        right_layout.addWidget(recent_title)

        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(lambda item: self.projectSelected.emit(item.data(Qt.UserRole)))
        right_layout.addWidget(self.recent_list)

        self.populate_recent()

        main_layout.addWidget(right_widget, stretch=1)

    def populate_recent(self):
        self.recent_list.clear()
        # Check default project.json or recent list
        projects = self.recent_projects
        if os.path.exists("project.json"):
            projects = ["project.json"] + [p for p in projects if p != "project.json"]

        if not projects:
            item = QListWidgetItem("No recent projects found. Click 'New Project' to begin.")
            item.setFlags(Qt.NoItemFlags)
            self.recent_list.addItem(item)
            return

        for p in projects:
            if os.path.exists(p):
                item = QListWidgetItem(f"🎬  {os.path.basename(os.path.dirname(os.path.abspath(p))) or 'project'} ({p})")
                item.setData(Qt.UserRole, p)
                self.recent_list.addItem(item)
