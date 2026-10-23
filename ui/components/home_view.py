import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QPixmap, QColor, QFont, QPainter, QLinearGradient, QBrush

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
                background-color: #0f1015;
                color: #f0f0f2;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            }
            QPushButton {
                background-color: #1a1b22;
                border: 1px solid #2a2b36;
                border-radius: 8px;
                padding: 12px 20px;
                color: #ffffff;
                font-size: 13px;
                font-weight: 600;
                text-align: left;
            }
            QPushButton:hover {
                background-color: #242633;
                border-color: #6E56F8;
            }
            QPushButton#primaryBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6E56F8, stop:1 #9b51e0);
                border: none;
                text-align: center;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#primaryBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c65ff, stop:1 #a862ed);
            }
            QListWidget {
                background-color: #15161c;
                border: 1px solid #23242e;
                border-radius: 8px;
                padding: 8px;
            }
            QListWidget::item {
                background-color: #1c1d26;
                border: 1px solid #262833;
                border-radius: 6px;
                margin: 4px 0px;
                padding: 12px;
                color: #e0e0e5;
            }
            QListWidget::item:hover {
                background-color: #252736;
                border-color: #6E56F8;
                color: #ffffff;
            }
            QLabel#sectionHeader {
                font-size: 15px;
                font-weight: 700;
                color: #ffffff;
                letter-spacing: 0.5px;
            }
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Column: Brand Hero & Primary Actions
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(60, 60, 40, 60)
        left_layout.setSpacing(24)

        # Logo & App Title Badge
        brand_layout = QHBoxLayout()
        logo_badge = QLabel("⚡")
        logo_badge.setFixedSize(48, 48)
        logo_badge.setAlignment(Qt.AlignCenter)
        logo_badge.setStyleSheet("font-size: 24px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #6E56F8, stop:1 #ff5e62); border-radius: 12px; color: white;")
        brand_layout.addWidget(logo_badge)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(2)
        title_label = QLabel("ANIME AI STUDIO")
        title_label.setStyleSheet("font-size: 20px; font-weight: 900; letter-spacing: 1.5px; color: #ffffff;")
        edition_label = QLabel("PRO ENTERPRISE EDITION")
        edition_label.setStyleSheet("font-size: 10px; font-weight: 700; color: #6E56F8; letter-spacing: 2px;")
        title_layout.addWidget(title_label)
        title_layout.addWidget(edition_label)
        brand_layout.addLayout(title_layout)
        brand_layout.addStretch()
        left_layout.addLayout(brand_layout)

        left_layout.addSpacing(10)

        # Tagline / Subtitle
        subtitle = QLabel("Turn raw video files and manga chapters into fully narrated cinematic anime recaps, vertical shorts, and high-converting thumbnails using state-of-the-art AI pipelines.")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 13px; color: #9ba1b0; line-height: 1.5;")
        left_layout.addWidget(subtitle)

        left_layout.addSpacing(16)

        # Action Buttons with Icons
        self.btn_new = QPushButton("✨  Create New AI Project")
        self.btn_new.setObjectName("primaryBtn")
        self.btn_new.setMinimumHeight(48)
        self.btn_new.clicked.connect(self.newProjectClicked.emit)
        left_layout.addWidget(self.btn_new)

        self.btn_open = QPushButton("📂  Open Existing Project...")
        self.btn_open.setMinimumHeight(44)
        self.btn_open.clicked.connect(self.openProjectClicked.emit)
        left_layout.addWidget(self.btn_open)

        self.btn_settings = QPushButton("⚙️  Global Settings & API Keys")
        self.btn_settings.setMinimumHeight(44)
        self.btn_settings.clicked.connect(self.settingsClicked.emit)
        left_layout.addWidget(self.btn_settings)

        left_layout.addStretch()

        footer_layout = QHBoxLayout()
        footer_label = QLabel("v1.0.0 • Python 3.11 / PySide6 • LGPL Compliant")
        footer_label.setStyleSheet("font-size: 11px; color: #5c6275;")
        footer_layout.addWidget(footer_label)
        footer_layout.addStretch()
        left_layout.addLayout(footer_layout)

        main_layout.addWidget(left_widget, stretch=1)

        # Right Column: Recent Work & Cinematic Anime Accent Card
        right_widget = QWidget()
        right_widget.setStyleSheet("background-color: #13141a; border-left: 1px solid #1f202b;")
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(40, 60, 60, 60)
        right_layout.setSpacing(20)

        recent_title = QLabel("Recent Projects")
        recent_title.setObjectName("sectionHeader")
        right_layout.addWidget(recent_title)

        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(lambda item: self.projectSelected.emit(item.data(Qt.UserRole)))
        right_layout.addWidget(self.recent_list)

        self.populate_recent()

        # Bottom Professional Feature Banner / Quick Stats Card
        banner_frame = QFrame()
        banner_frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1a1c29, stop:1 #221b33);
                border: 1px solid #32284c;
                border-radius: 10px;
                padding: 16px;
            }
        """)
        banner_layout = QVBoxLayout(banner_frame)
        banner_title = QLabel("🚀 Enterprise Pipeline Ready")
        banner_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #b19efd; background: transparent;")
        banner_desc = QLabel("Scene detection, faster-whisper transcription, neural TTS synthesis, and automated 9:16 shorts framing are fully configured.")
        banner_desc.setWordWrap(True)
        banner_desc.setStyleSheet("font-size: 11px; color: #8e94a8; background: transparent; line-height: 1.4;")
        banner_layout.addWidget(banner_title)
        banner_layout.addWidget(banner_desc)

        right_layout.addWidget(banner_frame)

        main_layout.addWidget(right_widget, stretch=1)

    def populate_recent(self):
        self.recent_list.clear()
        projects = self.recent_projects
        if os.path.exists("project.json"):
            projects = ["project.json"] + [p for p in projects if p != "project.json"]

        if not projects:
            item = QListWidgetItem("No recent projects found. Click 'Create New AI Project' to begin.")
            item.setFlags(Qt.NoItemFlags)
            item.setTextAlignment(Qt.AlignCenter)
            self.recent_list.addItem(item)
            return

        for p in projects:
            if os.path.exists(p):
                proj_name = os.path.basename(os.path.dirname(os.path.abspath(p))) or "Anime Project"
                item = QListWidgetItem(f"🎬  {proj_name}\n      {os.path.abspath(p)}")
                item.setData(Qt.UserRole, p)
                self.recent_list.addItem(item)
