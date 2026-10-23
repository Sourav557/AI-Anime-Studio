import sys
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTabWidget, QListWidget, QListWidgetItem,
    QGridLayout, QScrollArea, QFileDialog, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon, QPixmap, QColor

class ImportPanel(QWidget):
    media_imported = Signal(list)
    media_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.media_items = []
        self.current_view_mode = "grid"
        self.current_tab = "All"
        self.setAcceptDrops(True)
        self.init_ui()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        files = []
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path and os.path.isfile(path):
                ext = os.path.splitext(path)[1].lower()
                if ext in ['.mp4', '.avi', '.mov', '.mkv', '.mp3', '.wav', '.aac', '.flac', '.png', '.jpg', '.jpeg', '.webp']:
                    files.append(path)
        if files:
            self.add_media(files)
            event.acceptProposedAction()

    def init_ui(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: #e0e0e0;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #2a2a2a;
                border: 1px solid #3a3a3a;
                border-radius: 4px;
                padding: 6px 10px;
                color: #ffffff;
            }
            QLineEdit:focus {
                border: 1px solid #007acc;
            }
            QPushButton {
                background-color: #333333;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                color: #ffffff;
            }
            QPushButton:hover {
                background-color: #3d3d3d;
            }
            QPushButton:pressed {
                background-color: #252525;
            }
            QPushButton#primaryBtn {
                background-color: #007acc;
            }
            QPushButton#primaryBtn:hover {
                background-color: #0098ff;
            }
            QTabWidget::pane {
                border: none;
                background-color: #1e1e1e;
            }
            QTabBar::tab {
                background-color: #252525;
                color: #aaaaaa;
                padding: 8px 16px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #1e1e1e;
                color: #ffffff;
                border-bottom: 2px solid #007acc;
            }
            QListWidget {
                background-color: #181818;
                border: 1px solid #2a2a2a;
                border-radius: 4px;
                padding: 4px;
            }
            QListWidget::item {
                background-color: #252525;
                border-radius: 4px;
                margin: 2px;
                padding: 4px;
            }
            QListWidget::item:selected {
                background-color: #007acc;
                color: white;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        # Drag and Drop Banner/Dropzone Widget at the top
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        self.drop_zone.setAcceptDrops(True)
        self.drop_zone.setMinimumHeight(80)
        self.drop_zone.setStyleSheet("""
            QFrame#dropZone {
                background-color: #252525;
                border: 2px dashed #007acc;
                border-radius: 6px;
            }
            QFrame#dropZone:hover {
                background-color: #2a2a2a;
                border: 2px dashed #0098ff;
            }
        """)
        drop_layout = QVBoxLayout(self.drop_zone)
        drop_label = QLabel("Drag & Drop media files here (Video, Audio, Images)")
        drop_label.setAlignment(Qt.AlignCenter)
        drop_label.setStyleSheet("color: #aaaaaa; font-size: 13px; background: transparent;")
        drop_layout.addWidget(drop_label)

        self.drop_zone.dragEnterEvent = self.dragEnterEvent
        self.drop_zone.dropEvent = self.dropEvent
        main_layout.addWidget(self.drop_zone)

        # Top Header: Title & Import Button
        header_layout = QHBoxLayout()
        title_label = QLabel("Import Media")
        title_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        header_layout.addWidget(title_label)

        header_layout.addStretch()

        self.import_btn = QPushButton("Import Media")
        self.import_btn.setObjectName("primaryBtn")
        self.import_btn.clicked.connect(self.open_file_dialog)
        header_layout.addWidget(self.import_btn)

        main_layout.addLayout(header_layout)

        # Search Bar & View Mode Toggle
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search media...")
        self.search_input.textChanged.connect(self.filter_media)
        search_layout.addWidget(self.search_input)

        self.grid_btn = QPushButton("Grid")
        self.grid_btn.setCheckable(True)
        self.grid_btn.setChecked(True)
        self.grid_btn.clicked.connect(lambda: self.set_view_mode("grid"))
        search_layout.addWidget(self.grid_btn)

        self.list_btn = QPushButton("List")
        self.list_btn.setCheckable(True)
        self.list_btn.clicked.connect(lambda: self.set_view_mode("list"))
        search_layout.addWidget(self.list_btn)

        main_layout.addLayout(search_layout)

        # Tabs for Media Categories
        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_media_view("All"), "All")
        self.tabs.addTab(self.create_media_view("Video"), "Video")
        self.tabs.addTab(self.create_media_view("Audio"), "Audio")
        self.tabs.addTab(self.create_media_view("Images"), "Images")
        self.tabs.currentChanged.connect(self.on_tab_changed)

        main_layout.addWidget(self.tabs)

    def create_media_view(self, category):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)

        lw = QListWidget()
        lw.setAcceptDrops(True)
        lw.setDragDropMode(QListWidget.DropOnly)
        lw.dragEnterEvent = lambda e: e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()
        lw.dropEvent = self.dropEvent

        lw.setViewMode(QListWidget.IconMode if self.current_view_mode == "grid" else QListWidget.ListMode)
        lw.setResizeMode(QListWidget.Adjust)
        lw.setMovement(QListWidget.Static)
        lw.setIconSize(QSize(120, 80))
        lw.setSpacing(10)
        lw.itemDoubleClicked.connect(lambda item: self.media_selected.emit(item.data(Qt.UserRole)))

        layout.addWidget(lw)
        container.list_widget = lw
        return container

    def set_view_mode(self, mode):
        self.current_view_mode = mode
        if mode == "grid":
            self.grid_btn.setChecked(True)
            self.list_btn.setChecked(False)
        else:
            self.list_btn.setChecked(True)
            self.grid_btn.setChecked(False)

        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            lw = widget.list_widget
            lw.setViewMode(QListWidget.IconMode if mode == "grid" else QListWidget.ListMode)
            lw.setIconSize(QSize(120, 80) if mode == "grid" else QSize(32, 32))

    def on_tab_changed(self, index):
        self.current_tab = self.tabs.tabText(index)
        self.populate_media()

    def open_file_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Import Media", "", "Media Files (*.mp4 *.avi *.mov *.mkv *.mp3 *.wav *.png *.jpg *.jpeg *.webp)"
        )
        if files:
            self.add_media(files)

    def add_media(self, file_paths):
        for path in file_paths:
            if path not in self.media_items:
                self.media_items.append(path)
        self.populate_media()
        self.media_imported.emit(file_paths)

    def filter_media(self, query):
        self.populate_media(query)

    def populate_media(self, query=""):
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            cat = self.tabs.tabText(i)
            lw = widget.list_widget
            lw.clear()

            for path in self.media_items:
                filename = os.path.basename(path)
                if query and query.lower() not in filename.lower():
                    continue

                ext = os.path.splitext(path)[1].lower()
                is_video = ext in ['.mp4', '.avi', '.mov', '.mkv']
                is_audio = ext in ['.mp3', '.wav', '.aac', '.flac']
                is_image = ext in ['.png', '.jpg', '.jpeg', '.webp']

                if cat == "Video" and not is_video: continue
                if cat == "Audio" and not is_audio: continue
                if cat == "Images" and not is_image: continue

                item = QListWidgetItem(filename)
                item.setData(Qt.UserRole, path)

                # Placeholder icon or thumbnail
                pixmap = QPixmap(120, 80)
                pixmap.fill(QColor("#2a2a2a"))
                item.setIcon(QIcon(pixmap))

                lw.addItem(item)
