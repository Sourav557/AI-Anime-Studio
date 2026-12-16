"""Professional media library for importing and browsing source assets."""
import os

from PySide6.QtCore import Qt, Signal, QSize, QRectF
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QWidget, QVBoxLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QTabWidget, QListWidget,
                               QListWidgetItem, QFileDialog, QFrame, QMessageBox,
                               QSizePolicy)

from ui.theme.icons import icon, icon_pixmap
from ui.theme.tokens import TOKENS, PAINT

VIDEO_EXT = ('.mp4', '.avi', '.mov', '.mkv')
AUDIO_EXT = ('.mp3', '.wav', '.aac', '.flac')
IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.webp')
PDF_EXT = ('.pdf',)


class MediaListWidget(QListWidget):
    """List widget that supports reordering, external drops and deletion."""
    orderChanged = Signal()
    removeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.external_drop_handler = None
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QListWidget.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)

    def _is_internal(self, event):
        mime = event.mimeData()
        return (
            event.source() in (self, self.viewport())
            or mime.hasFormat("application/x-qabstractitemmodeldatalist"))

    def dragEnterEvent(self, event):
        if self._is_internal(event):
            event.acceptProposedAction()
        elif event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._is_internal(event) or event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.removeRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event):
        if self._is_internal(event):
            super().dropEvent(event)
            if event.isAccepted():
                self.orderChanged.emit()
            event.acceptProposedAction()
        elif event.mimeData().hasUrls() and self.external_drop_handler:
            self.external_drop_handler(event)
        else:
            event.ignore()


class ImportPanel(QWidget):
    media_imported = Signal(list)
    media_selected = Signal(str)
    media_reordered = Signal(list)
    media_removed = Signal(list)

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.media_items = []
        self.current_view_mode = "grid"
        self.current_tab = "All"
        self._query = ""
        self._thumb_cache = {}
        self.setAcceptDrops(True)
        self.init_ui()
        self.update_theme(theme)

    # ------------------------------------------------------------------ drag/drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_zone.setProperty("drag", True)
            self._repolish(self.drop_zone)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.drop_zone.setProperty("drag", False)
        self._repolish(self.drop_zone)

    def dropEvent(self, event):
        self.drop_zone.setProperty("drag", False)
        self._repolish(self.drop_zone)
        files = []
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path and os.path.isfile(path):
                if os.path.splitext(path)[1].lower() in VIDEO_EXT + AUDIO_EXT + IMAGE_EXT + PDF_EXT:
                    files.append(path)
        if files:
            self.add_media(files)
            event.acceptProposedAction()

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ------------------------------------------------------------------ UI
    def init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        heading = QHBoxLayout()
        heading.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        t = QLabel("Source media")
        t.setObjectName("sectionTitle")
        s = QLabel("Import the footage, audio and pages this recap is built from.")
        s.setObjectName("pageSubtitle")
        titles.addWidget(t)
        titles.addWidget(s)
        heading.addLayout(titles)
        heading.addStretch()
        self.import_btn = QPushButton("  Import media")
        self.import_btn.setObjectName("primaryBtn")
        self.import_btn.setCursor(Qt.PointingHandCursor)
        self.import_btn.setIcon(icon("plus", PAINT["paper"], 14))
        self.import_btn.clicked.connect(self.open_file_dialog)
        heading.addWidget(self.import_btn)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setObjectName("dangerBtn")
        self.remove_btn.setEnabled(False)
        self.remove_btn.setVisible(False)
        self.remove_btn.clicked.connect(self.remove_selected)
        heading.addWidget(self.remove_btn)
        root.addLayout(heading)

        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        self.drop_zone.setFixedHeight(88)
        self.drop_zone.setCursor(Qt.PointingHandCursor)
        drop_layout = QHBoxLayout(self.drop_zone)
        drop_layout.setContentsMargins(18, 10, 18, 10)
        drop_layout.setSpacing(12)
        self.drop_icon = QLabel()
        self.drop_icon.setFixedSize(34, 34)
        self.drop_icon.setAlignment(Qt.AlignCenter)
        drop_layout.addWidget(self.drop_icon)
        drop_text = QVBoxLayout()
        drop_text.setSpacing(1)
        self.drop_title = QLabel("Drop media here to import")
        self.drop_title.setObjectName("dropTitle")
        self.drop_hint = QLabel("Video, audio, images, PDF chapters or a comic folder")
        self.drop_hint.setObjectName("muted")
        drop_text.addWidget(self.drop_title)
        drop_text.addWidget(self.drop_hint)
        drop_layout.addLayout(drop_text)
        drop_layout.addStretch()
        self.drop_browse = QLabel("Browse")
        self.drop_browse.setObjectName("linkLabel")
        drop_layout.addWidget(self.drop_browse)
        self.drop_zone.dragEnterEvent = self.dragEnterEvent
        self.drop_zone.dragLeaveEvent = self.dragLeaveEvent
        self.drop_zone.dropEvent = self.dropEvent
        self.drop_zone.mousePressEvent = lambda event: self.open_file_dialog()
        root.addWidget(self.drop_zone)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search media by file name...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.filter_media)
        self.search_input.setMaximumWidth(360)
        toolbar.addWidget(self.search_input, 1)
        toolbar.addStretch()

        self.grid_btn = QPushButton("Grid")
        self.grid_btn.setObjectName("segBtn")
        self.grid_btn.setCheckable(True)
        self.grid_btn.setChecked(True)
        self.grid_btn.clicked.connect(lambda: self.set_view_mode("grid"))
        toolbar.addWidget(self.grid_btn)

        self.list_btn = QPushButton("List")
        self.list_btn.setObjectName("segBtn")
        self.list_btn.setCheckable(True)
        self.list_btn.clicked.connect(lambda: self.set_view_mode("list"))
        toolbar.addWidget(self.list_btn)
        root.addLayout(toolbar)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.create_media_view("All"), "All")
        self.tabs.addTab(self.create_media_view("Video"), "Video")
        self.tabs.addTab(self.create_media_view("Audio"), "Audio")
        self.tabs.addTab(self.create_media_view("Images"), "Images")
        self.tabs.currentChanged.connect(self.on_tab_changed)
        root.addWidget(self.tabs, 1)

    def create_media_view(self, category):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        lw = MediaListWidget()
        lw.setObjectName("mediaList")
        lw.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lw.setWordWrap(True)
        lw.setSpacing(5)
        lw.setUniformItemSizes(False)
        lw.external_drop_handler = self.dropEvent
        lw.orderChanged.connect(lambda widget=lw: self._on_order_changed(widget))
        lw.removeRequested.connect(self.remove_selected)
        lw.itemDoubleClicked.connect(lambda item: self.media_selected.emit(item.data(Qt.UserRole)))

        empty = QLabel("Nothing imported yet.\nUse Import media or drop files above to get started.")
        empty.setObjectName("emptyState")
        empty.setAlignment(Qt.AlignCenter)
        empty.setWordWrap(True)

        layout.addWidget(lw, 1)
        layout.addWidget(empty)
        container.list_widget = lw
        container.empty = empty
        return container

    # ------------------------------------------------------------------ data
    def add_media(self, file_paths):
        for path in file_paths:
            if path not in self.media_items:
                self.media_items.append(path)
        self.populate_media()
        self.media_imported.emit(file_paths)

    def open_file_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Import Media", "",
            "Media Files (*.mp4 *.avi *.mov *.mkv *.mp3 *.wav *.aac *.flac *.png *.jpg *.jpeg *.webp *.pdf)")
        if files:
            self.add_media(files)

    def remove_selected(self):
        current = self.tabs.currentWidget()
        if current is None:
            return
        paths = [
            item.data(Qt.UserRole) for item in current.list_widget.selectedItems()
            if item.data(Qt.UserRole)
        ]
        if not paths:
            QMessageBox.information(
                self, "Remove media", "Select one or more media items first.")
            return
        names = "\n".join(os.path.basename(path) for path in paths[:10])
        if len(paths) > 10:
            names += f"\n…and {len(paths) - 10} more"
        answer = QMessageBox.question(
            self, "Remove media",
            f"Remove {len(paths)} item(s) from this project?\n\n{names}\n\n"
            "The files stay on disk.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        removed = set(paths)
        self.media_items = [path for path in self.media_items if path not in removed]
        self.populate_media()
        self.media_removed.emit(list(paths))

    def filter_media(self, query):
        self._query = query or ""
        self.populate_media()

    def on_tab_changed(self, index):
        self.current_tab = self.tabs.tabText(index)
        self.populate_media()

    def populate_media(self):
        has_media = bool(self.media_items)
        self.remove_btn.setEnabled(has_media)
        self.remove_btn.setVisible(has_media)
        query = self._query.lower()
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            category = self.tabs.tabText(i)
            lw = widget.list_widget
            lw.clear()

            for path in self.media_items:
                filename = os.path.basename(path)
                if query and query not in filename.lower():
                    continue
                ext = os.path.splitext(path)[1].lower()
                is_video = ext in VIDEO_EXT
                is_audio = ext in AUDIO_EXT
                is_image = ext in IMAGE_EXT
                is_pdf = ext in PDF_EXT
                if category == "Video" and not is_video:
                    continue
                if category == "Audio" and not is_audio:
                    continue
                if category == "Images" and not (is_image or is_pdf):
                    continue

                item = QListWidgetItem(filename)
                item.setData(Qt.UserRole, path)
                item.setFlags(item.flags() | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled)
                item.setToolTip(path)
                item.setIcon(QIcon(self._thumbnail(path, ext, is_video, is_audio, is_image)))
                lw.addItem(item)

            widget.empty.setVisible(lw.count() == 0)
            lw.setVisible(lw.count() > 0)

        self.apply_view_mode(self.current_view_mode)

    def _on_order_changed(self, list_widget):
        ordered = [
            list_widget.item(i).data(Qt.UserRole)
            for i in range(list_widget.count())
            if list_widget.item(i).data(Qt.UserRole)
        ]
        if not ordered:
            return
        visible = set(ordered)
        positions = [i for i, path in enumerate(self.media_items) if path in visible]
        merged = list(self.media_items)
        for position, path in zip(positions, ordered):
            merged[position] = path
        self.media_items = merged
        self.media_reordered.emit(list(self.media_items))

    def set_view_mode(self, mode):
        self.current_view_mode = mode
        self.grid_btn.setChecked(mode == "grid")
        self.list_btn.setChecked(mode == "list")
        self.apply_view_mode(mode)

    def apply_view_mode(self, mode):
        for i in range(self.tabs.count()):
            lw = self.tabs.widget(i).list_widget
            if mode == "grid":
                lw.setViewMode(QListWidget.IconMode)
                lw.setIconSize(QSize(156, 88))
                lw.setGridSize(QSize(174, 138))
                lw.setResizeMode(QListWidget.Adjust)
                lw.setMovement(QListWidget.Snap)
            else:
                lw.setViewMode(QListWidget.ListMode)
                lw.setIconSize(QSize(40, 26))
                lw.setGridSize(QSize())
                lw.setResizeMode(QListWidget.Adjust)

    # ------------------------------------------------------------------ thumbnails
    def _thumbnail(self, path, ext, is_video, is_audio, is_image):
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            key = (path, 0)
        if key in self._thumb_cache:
            return self._thumb_cache[key]

        target = QSize(156, 88)
        canvas = QPixmap(target)
        base = PAINT["card"] if self.theme_name == "dark" else PAINT["paper"]
        canvas.fill(QColor(base))
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, target.width(), target.height()), 8, 8)
        painter.setClipPath(clip)
        painted = False

        if is_image and os.path.isfile(path):
            source = QPixmap(path)
            if not source.isNull():
                scaled = source.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                x = (scaled.width() - target.width()) // 2
                y = (scaled.height() - target.height()) // 2
                painter.drawPixmap(0, 0, scaled.copy(x, y, target.width(), target.height()))
                painted = True
        elif is_video and os.path.isfile(path):
            try:
                import cv2
                cap = cv2.VideoCapture(path)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) / 2)))
                    ok, frame = cap.read()
                    cap.release()
                    if ok:
                        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        h, w, _ = frame.shape
                        image = QPixmap.fromImage(
                            QImage(frame.data, w, h, 3 * w, QImage.Format_RGB888).copy())
                        scaled = image.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                        x = (scaled.width() - target.width()) // 2
                        y = (scaled.height() - target.height()) // 2
                        painter.drawPixmap(0, 0, scaled.copy(x, y, target.width(), target.height()))
                        painted = True
            except Exception:
                painted = False

        if not painted:
            icon_name = "waveform" if is_audio else ("image" if is_image else "play")
            painter.fillRect(canvas.rect(), QColor(base))
            pix = icon_pixmap(icon_name, PAINT["accent"], 26)
            painter.drawPixmap((target.width() - 26) // 2, 18, pix)
        painter.end()
        self._thumb_cache[key] = canvas
        return canvas

    # ------------------------------------------------------------------ theme
    def update_theme(self, theme: str):
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])
        self._thumb_cache.clear()
        self.drop_zone.setStyleSheet(f"""
            QFrame#dropZone {{
                background-color: {t["card"]};
                border: 1px dashed {t["border"]};
                border-radius: 9px;
            }}
            QFrame#dropZone:hover, QFrame#dropZone[drag="true"] {{
                border-color: {t["accent"]};
                background-color: {t["card_hover"]};
            }}
        """)
        self.drop_icon.setPixmap(icon_pixmap("folder", t["accent"], 24))
        self.drop_title.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {t['text']}; background: transparent;")
        self.drop_hint.setStyleSheet(f"font-size: 11px; color: {t['muted']}; background: transparent;")
        self.drop_browse.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {t['accent']}; background: transparent;")
        self.import_btn.setIcon(icon("plus", PAINT["paper"], 14))
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            widget.empty.setStyleSheet(
                f"font-size: 12px; color: {t['muted']}; background: transparent; padding: 40px;")
        self.populate_media()
