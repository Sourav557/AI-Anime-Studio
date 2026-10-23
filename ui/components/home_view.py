import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QFont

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
                color: #E0E0E0;
                font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
                font-size: 13px;
            }
            QLabel {
                background: transparent;
            }
            QLabel#editionLabel {
                font-size: 10px;
                font-weight: 600;
                color: #8E8E99;
                letter-spacing: 2px;
            }
            QLabel#sectionHeader {
                font-size: 14px;
                font-weight: 600;
                color: #FFFFFF;
                letter-spacing: 0.5px;
            }
            /* Primary Button */
            QPushButton#primaryBtn {
                background-color: #6E56F8;
                border: none;
                border-radius: 6px;
                padding: 12px 24px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 600;
                text-align: center;
                max-height: 48px;
            }
            QPushButton#primaryBtn:hover {
                background-color: #7C65FF;
            }
            QPushButton#primaryBtn:pressed {
                background-color: #5E45E0;
            }
            /* Secondary Ghost Buttons */
            QPushButton#ghostBtn {
                background-color: transparent;
                border: 1px solid #333340;
                border-radius: 6px;
                padding: 8px 16px;
                color: #C0C0C0;
                font-size: 13px;
                font-weight: 500;
                text-align: left;
                max-height: 40px;
                min-height: 40px;
            }
            QPushButton#ghostBtn:hover {
                background-color: #1E1E24;
                border-color: #6E56F8;
                color: #FFFFFF;
            }
            /* Recent Projects List */
            QListWidget {
                background-color: #18181D;
                border: 1px solid #2C2C35;
                border-radius: 8px;
                padding: 6px;
            }
            QListWidget::item {
                background-color: #1E1E24;
                border: 1px solid #2C2C35;
                border-radius: 8px;
                margin: 4px 0px;
                padding: 12px 14px;
                color: #E0E0E5;
            }
            QListWidget::item:hover {
                background-color: #25252E;
                border-color: #6E56F8;
                color: #FFFFFF;
            }
            QListWidget::item:selected {
                background-color: #6E56F8;
                border-color: #6E56F8;
                color: #FFFFFF;
            }
            /* Pipeline Card */
            QFrame#infoCard {
                background-color: #18181D;
                border: 1px solid #2C2C35;
                border-radius: 8px;
                padding: 16px;
            }
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Column: Brand Hero & Actions
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(60, 0, 40, 0)
        left_layout.setSpacing(20)

        left_layout.addStretch()

        # Logo & App Title
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(14)

        logo_badge = QLabel("⚡")
        logo_badge.setFixedSize(44, 44)
        logo_badge.setAlignment(Qt.AlignCenter)
        logo_badge.setStyleSheet("font-size: 22px; background: #6E56F8; border-radius: 10px; color: white;")
        brand_layout.addWidget(logo_badge)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(2)
        title_label = QLabel("ANIME AI STUDIO")
        title_label.setStyleSheet("font-size: 18px; font-weight: 800; letter-spacing: 1px; color: #FFFFFF;")

        edition_label = QLabel("PRO ENTERPRISE EDITION")
        edition_label.setObjectName("editionLabel")

        title_layout.addWidget(title_label)
        title_layout.addWidget(edition_label)
        brand_layout.addLayout(title_layout)
        brand_layout.addStretch()

        left_layout.addLayout(brand_layout)

        # Description
        subtitle = QLabel("Transform raw video files and manga chapters into fully narrated cinematic anime recaps, vertical shorts, and high-converting AI thumbnails.")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 13px; color: #9BA1B0; line-height: 1.4;")
        left_layout.addWidget(subtitle)

        left_layout.addSpacing(10)

        # Primary Button with Drop Shadow
        self.btn_new = QPushButton("✨  Create New AI Project")
        self.btn_new.setObjectName("primaryBtn")
        self.btn_new.setMinimumHeight(48)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(110, 86, 248, 80))
        shadow.setOffset(0, 4)
        self.btn_new.setGraphicsEffect(shadow)

        self.btn_new.clicked.connect(self.newProjectClicked.emit)
        left_layout.addWidget(self.btn_new)

        # Ghost Buttons (Shorter height, max-height 40px)
        self.btn_open = QPushButton("📂  Open Existing Project...")
        self.btn_open.setObjectName("ghostBtn")
        self.btn_open.clicked.connect(self.openProjectClicked.emit)
        left_layout.addWidget(self.btn_open)

        self.btn_settings = QPushButton("⚙️  Global Settings & API Keys")
        self.btn_settings.setObjectName("ghostBtn")
        self.btn_settings.clicked.connect(self.settingsClicked.emit)
        left_layout.addWidget(self.btn_settings)

        left_layout.addStretch()
        main_layout.addWidget(left_widget, stretch=1)

        # Right Column: Recent Work & Status Card
        right_widget = QWidget()
        right_widget.setStyleSheet("background-color: #18181D;")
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

        # Pipeline Info Card
        banner_frame = QFrame()
        banner_frame.setObjectName("infoCard")
        banner_layout = QVBoxLayout(banner_frame)
        banner_layout.setContentsMargins(12, 12, 12, 12)
        banner_layout.setSpacing(6)

        banner_title = QLabel("🚀 Enterprise Pipeline Ready")
        banner_title.setStyleSheet("font-size: 13px; font-weight: 600; color: #A29BFE;")

        banner_desc = QLabel("Scene detection, faster-whisper transcription, neural TTS synthesis, and automated 9:16 shorts framing are fully configured.")
        banner_desc.setWordWrap(True)
        banner_desc.setStyleSheet("font-size: 12px; color: #8E94A8;")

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
            # Empty State Widget
            empty_container = QWidget()
            empty_layout = QVBoxLayout(empty_container)
            empty_layout.setAlignment(Qt.AlignCenter)
            empty_layout.setSpacing(6)

            icon_lbl = QLabel("📁")
            icon_lbl.setStyleSheet("font-size: 28px; color: #444450;")
            icon_lbl.setAlignment(Qt.AlignCenter)

            text_lbl = QLabel("No other recent projects")
            text_lbl.setStyleSheet("font-size: 12px; color: #666675;")
            text_lbl.setAlignment(Qt.AlignCenter)

            empty_layout.addWidget(icon_lbl)
            empty_layout.addWidget(text_lbl)

            self.recent_list.setMinimumHeight(150)
            self.recent_list.setLayout(empty_layout)
            return

        for p in projects:
            if os.path.exists(p):
                proj_name = os.path.basename(os.path.dirname(os.path.abspath(p))) or "Anime Project"
                item = QListWidgetItem(f"🎬  {proj_name}\n      {p}")
                item.setData(Qt.UserRole, p)
                self.recent_list.addItem(item)
