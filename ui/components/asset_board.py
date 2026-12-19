"""Media-pool style Asset Board: folder bins, thumbnails, filters and inspector."""
import os
import subprocess
import sys

from PySide6.QtCore import Qt, Signal, QMimeData, QTimer, QSize, QRect, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QDrag, QFontMetrics, QImage,
                           QImageReader, QPainter, QPainterPath, QPixmap)
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
                               QPushButton, QRubberBand, QScrollArea, QSplitter,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from core.ffmpeg_utils import probe
from ui.theme.icons import icon, icon_pixmap
from ui.theme.tokens import TOKENS, PAINT

VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v")
AUDIO_EXT = (".mp3", ".wav", ".aac", ".flac", ".m4a")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
PDF_EXT = (".pdf",)


def file_kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return "Video"
    if ext in AUDIO_EXT:
        return "Audio"
    if ext in IMAGE_EXT:
        return "Image"
    if ext in PDF_EXT:
        return "PDF"
    return "File"


def fmt_duration(seconds):
    seconds = max(0, int(round(seconds or 0)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def fmt_size(size):
    size = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "0 B"


class AssetCard(QFrame):
    selected = Signal(object, object)
    reordered = Signal(str, str)
    removeRequested = Signal(str)
    revealRequested = Signal(str)

    def __init__(self, asset, index, thumb, theme="dark", parent=None):
        super().__init__(parent)
        self.asset = asset
        self.path = asset["path"]
        self.index = index
        self.theme_name = theme
        self.setObjectName("assetCard")
        self.setProperty("selected", "false")
        self.setFixedSize(168, 156)
        self.setCursor(Qt.PointingHandCursor)
        self.setAcceptDrops(True)
        self._press_pos = None
        self._thumbnail = thumb
        self._build()
        self.update_theme(theme)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 7)
        layout.setSpacing(3)

        self.img = QLabel()
        self.img.setFixedSize(152, 84)
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setPixmap(self._thumbnail)
        layout.addWidget(self.img)

        self.type_lbl = QLabel(self.asset["type"].upper())
        self.type_lbl.setObjectName("assetType")
        layout.addWidget(self.type_lbl, alignment=Qt.AlignLeft)

        self.name_lbl = QLabel()
        self.name_lbl.setObjectName("assetName")
        layout.addWidget(self.name_lbl)

        self.meta_lbl = QLabel(self.asset["summary"])
        self.meta_lbl.setObjectName("assetMeta")
        layout.addWidget(self.meta_lbl)
        for child in (self.img, self.type_lbl, self.name_lbl, self.meta_lbl):
            child.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._elide_name()

    def _elide_name(self):
        fm = QFontMetrics(self.name_lbl.font())
        self.name_lbl.setText(fm.elidedText(self.asset["name"], Qt.ElideMiddle, 148))

    def set_selected(self, selected):
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def update_theme(self, theme):
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])
        self.setStyleSheet(f"""
            QFrame#assetCard {{
                background-color: {t["card"]};
                border: 1px solid {t["border"]};
                border-radius: 8px;
            }}
            QFrame#assetCard:hover {{ border-color: {t["accent"]}; }}
            QFrame#assetCard[selected="true"] {{
                border: 2px solid {t["accent"]};
                background-color: {t["card_hover"]};
            }}
        """)
        self.type_lbl.setStyleSheet(f"""
            QLabel {{
                color: {t["accent"]}; background: {t["card_hover"]};
                border: 1px solid {t["border"]}; border-radius: 5px;
                padding: 1px 5px; font-size: 8px; font-weight: 700;
            }}
        """)
        self.name_lbl.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {t['text']}; background: transparent;")
        self.meta_lbl.setStyleSheet(f"font-size: 9px; color: {t['muted']}; background: transparent;")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_pos = event.position().toPoint()
            self.selected.emit(self.asset, event.modifiers())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self._press_pos is not None:
            if (event.position().toPoint() - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                self._press_pos = None
                drag = QDrag(self)
                mime = QMimeData()
                mime.setText(self.path)
                mime.setData("application/x-anime-asset", self.path.encode("utf-8"))
                drag.setMimeData(mime)
                drag.exec(Qt.MoveAction)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-anime-asset") or event.mimeData().hasText():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        data = event.mimeData()
        source = (
            bytes(data.data("application/x-anime-asset")).decode("utf-8")
            if data.hasFormat("application/x-anime-asset") else data.text())
        if source and source != self.path:
            self.reordered.emit(source, self.path)
            event.acceptProposedAction()
        else:
            event.ignore()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        reveal = menu.addAction("Reveal in folder")
        remove = menu.addAction("Remove from project")
        chosen = menu.exec(event.globalPos())
        if chosen == reveal:
            self.revealRequested.emit(self.path)
        elif chosen == remove:
            self.removeRequested.emit(self.path)


class AssetGridContainer(QWidget):
    rubberSelected = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._origin = None
        self._band = QRubberBand(QRubberBand.Rectangle, self)
        self._band.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._band.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._origin = event.position().toPoint()
            self._band.setGeometry(QRect(self._origin, QSize()))
            self._band.raise_()
            self._band.show()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._origin is not None and (event.buttons() & Qt.LeftButton):
            self._band.setGeometry(QRect(self._origin, event.position().toPoint()).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._origin is not None and event.button() == Qt.LeftButton:
            rect = QRect(self._origin, event.position().toPoint()).normalized()
            self._origin = None
            self._band.hide()
            self.rubberSelected.emit(rect, event.modifiers())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def update_theme(self, theme):
        t = TOKENS.get(theme, TOKENS["dark"])
        c = QColor(t["accent"])
        self._band.setStyleSheet(
            f"QRubberBand {{ background: rgba({c.red()}, {c.green()}, {c.blue()}, 42); "
            f"border: 1px solid {t['accent']}; }}")


class AssetBoardView(QWidget):
    assetsReordered = Signal()
    assetsChanged = Signal()

    def __init__(self, project, theme="dark", parent=None):
        super().__init__(parent)
        self.project = project
        self.theme_name = theme
        self.selected_path = None
        self.selected_paths = []
        self._selection_anchor = None
        self._cursor_index = -1
        self._folder_filter = None
        self._type_filter = "all"
        self._sort_mode = "order"
        self._columns = 3
        self._info_cache = {}
        self.cards = []
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.init_ui()
        self.update_theme(theme)

    # ------------------------------------------------------------------ UI
    def init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("assetSearch")
        self.search.setPlaceholderText("Search media...")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(230)
        self.search.textChanged.connect(self.populate_grid)
        toolbar.addWidget(self.search)

        self.type_combo = QComboBox()
        self.type_combo.addItem("All types", "all")
        self.type_combo.addItem("Video", "Video")
        self.type_combo.addItem("Image", "Image")
        self.type_combo.addItem("PDF", "PDF")
        self.type_combo.addItem("Audio", "Audio")
        self.type_combo.currentIndexChanged.connect(self._type_changed)
        self.type_combo.setFixedWidth(110)
        toolbar.addWidget(self.type_combo)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("File order", "order")
        self.sort_combo.addItem("Name", "name")
        self.sort_combo.addItem("Type", "type")
        self.sort_combo.setFixedWidth(110)
        self.sort_combo.currentIndexChanged.connect(self._sort_changed)
        toolbar.addWidget(self.sort_combo)

        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("muted")
        toolbar.addWidget(self.count_lbl)
        toolbar.addStretch()

        self.btn_tree = QPushButton()
        self.btn_tree.setObjectName("iconBtn")
        self.btn_tree.setFixedSize(30, 30)
        self.btn_tree.setCheckable(True)
        self.btn_tree.setChecked(True)
        self.btn_tree.setToolTip("Show / hide folder bins")
        self.btn_tree.clicked.connect(self._toggle_tree)
        toolbar.addWidget(self.btn_tree)

        self.btn_add = QPushButton("  Add media")
        self.btn_add.setObjectName("primaryBtn")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setIcon(icon("plus", PAINT["paper"], 14))
        self.btn_add.clicked.connect(self.import_media)
        toolbar.addWidget(self.btn_add)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setObjectName("iconBtn")
        self.btn_refresh.setFixedSize(30, 30)
        self.btn_refresh.setToolTip("Refresh metadata and thumbnails")
        self.btn_refresh.clicked.connect(self.refresh)
        toolbar.addWidget(self.btn_refresh)
        root.addLayout(toolbar)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.splitterMoved.connect(lambda *_: QTimer.singleShot(0, self._relayout))

        # Folder bins
        left = QWidget()
        left.setObjectName("assetTreePane")
        left.setMinimumWidth(150)
        left.setMaximumWidth(220)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(12, 10, 10, 10)
        ll.setSpacing(6)
        tree_title = QLabel("Project media")
        tree_title.setObjectName("sectionTitle")
        ll.addWidget(tree_title)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self._tree_clicked)
        ll.addWidget(self.tree)
        self.tree_pane = left
        self.splitter.addWidget(left)

        # Asset grid
        center = QWidget()
        center.setObjectName("assetCenterPane")
        cl = QVBoxLayout(center)
        cl.setContentsMargins(12, 6, 12, 10)
        cl.setSpacing(6)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_container = AssetGridContainer()
        self.grid_container.rubberSelected.connect(self._rubber_select)
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(2, 2, 2, 2)
        self.grid_layout.setSpacing(12)
        self.grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll.setWidget(self.grid_container)
        cl.addWidget(self.scroll, 1)
        self.splitter.addWidget(center)

        # Inspector
        self.inspector = QFrame()
        self.inspector.setObjectName("panelCard")
        self.inspector.setFixedWidth(268)
        il = QVBoxLayout(self.inspector)
        il.setContentsMargins(14, 12, 14, 12)
        il.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("Inspector")
        title.setObjectName("sectionTitle")
        head.addWidget(title)
        head.addStretch()
        self.btn_close_inspector = QPushButton("✕")
        self.btn_close_inspector.setObjectName("iconBtn")
        self.btn_close_inspector.setFixedSize(24, 24)
        self.btn_close_inspector.setToolTip("Close inspector")
        self.btn_close_inspector.setAccessibleName("Close inspector")
        self.btn_close_inspector.setToolTip("Close inspector")
        self.btn_close_inspector.clicked.connect(self.hide_inspector)
        head.addWidget(self.btn_close_inspector)
        il.addLayout(head)

        self.preview = QLabel()
        self.preview.setFixedSize(240, 135)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setObjectName("previewBox")
        il.addWidget(self.preview)
        self.insp_name = QLabel("")
        self.insp_name.setObjectName("projName")
        self.insp_name.setWordWrap(True)
        il.addWidget(self.insp_name)
        self.insp_meta = QLabel("")
        self.insp_meta.setObjectName("muted")
        self.insp_meta.setWordWrap(True)
        il.addWidget(self.insp_meta)
        self.insp_path = QLabel("")
        self.insp_path.setObjectName("fieldHint")
        self.insp_path.setWordWrap(True)
        self.insp_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        il.addWidget(self.insp_path)
        il.addStretch()
        actions = QHBoxLayout()
        self.btn_reveal = QPushButton("Reveal")
        self.btn_reveal.setObjectName("ghostBtn")
        self.btn_reveal.clicked.connect(lambda: self.reveal(self.selected_path))
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setObjectName("dangerBtn")
        self.btn_remove.clicked.connect(self.remove_selected)
        actions.addWidget(self.btn_reveal)
        actions.addWidget(self.btn_remove)
        il.addLayout(actions)
        self.inspector.setVisible(False)
        self.splitter.addWidget(self.inspector)
        self.splitter.setSizes([180, 560, 0])
        root.addWidget(self.splitter, 1)

        self._populate_tree()
        self.populate_grid()

    # ------------------------------------------------------------------ data
    def _sources(self):
        sources = []
        for path in getattr(self.project, "source_files", []):
            if os.path.isdir(path):
                sources.extend(
                    os.path.join(path, name) for name in sorted(os.listdir(path))
                    if name.lower().endswith(VIDEO_EXT + AUDIO_EXT + IMAGE_EXT + PDF_EXT))
            else:
                sources.append(path)
        return sources

    def _visible_sources(self):
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        sources = []
        for path in self._sources():
            kind = file_kind(path)
            if self._type_filter != "all" and kind != self._type_filter:
                continue
            if self._folder_filter and os.path.dirname(path) != self._folder_filter:
                continue
            if query and query not in os.path.basename(path).lower():
                continue
            sources.append(path)
        if self._sort_mode == "name":
            sources.sort(key=lambda p: os.path.basename(p).lower())
        elif self._sort_mode == "type":
            sources.sort(key=lambda p: (file_kind(p), os.path.basename(p).lower()))
        return sources

    def _info(self, path):
        try:
            key = (path, os.path.getmtime(path) if os.path.exists(path) else 0, self.theme_name)
        except OSError:
            key = (path, 0, self.theme_name)
        if key in self._info_cache:
            return self._info_cache[key]

        info = {
            "path": path, "name": os.path.basename(path), "type": file_kind(path),
            "width": None, "height": None, "duration": None, "fps": None,
            "size": os.path.getsize(path) if os.path.isfile(path) else 0,
            "thumb": self._placeholder(file_kind(path)),
            "summary": "",
        }
        if not os.path.exists(path):
            info["type"] = "Missing"
            info["thumb"] = self._placeholder("Missing")
            info["summary"] = "File not found"
            self._info_cache[key] = info
            return info
        if os.path.isdir(path):
            info["type"] = "Folder"
            info["thumb"] = self._placeholder("Folder")
            info["summary"] = "Folder"
            self._info_cache[key] = info
            return info

        kind = info["type"]
        if kind == "Image":
            reader = QImageReader(path)
            size = reader.size()
            if size.isValid():
                info["width"], info["height"] = size.width(), size.height()
            src = QPixmap(path)
            if not src.isNull():
                info["thumb"] = self._fit_thumb(src)
        elif kind == "Video":
            try:
                meta = probe(path)
                info["width"], info["height"] = meta.get("width"), meta.get("height")
                info["duration"], info["fps"] = meta.get("duration"), meta.get("fps")
            except Exception:
                pass
            info["thumb"] = self._video_thumb(path)
        elif kind == "Audio":
            try:
                meta = probe(path)
                info["duration"] = meta.get("duration")
            except Exception:
                pass
            info["thumb"] = self._placeholder("Audio")
        else:
            info["thumb"] = self._placeholder("File")

        bits = [kind]
        if info["width"] and info["height"]:
            bits.append(f"{info['width']}×{info['height']}")
        if info["duration"]:
            bits.append(fmt_duration(info["duration"]))
        info["summary"] = " · ".join(bits)
        self._info_cache[key] = info
        return info

    def _fit_thumb(self, src):
        target = QSize(152, 84)
        canvas = QPixmap(target)
        canvas.fill(QColor(PAINT["card"] if self.theme_name == "dark" else TOKENS["light"]["surface"]))
        p = QPainter(canvas)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, target.width(), target.height(), 8, 8)
        p.setClipPath(clip)
        scaled = src.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap(0, 0, scaled.copy((scaled.width() - target.width()) // 2,
                                       (scaled.height() - target.height()) // 2,
                                       target.width(), target.height()))
        p.end()
        return canvas

    def _video_thumb(self, path):
        try:
            import cv2
            cap = cv2.VideoCapture(path)
            if not cap.isOpened():
                return self._placeholder("Video")
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) / 2)))
            ok, frame = cap.read()
            cap.release()
            if ok:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, _ = frame.shape
                image = QImage(frame.data, w, h, 3 * w, QImage.Format_RGB888).copy()
                return self._fit_thumb(QPixmap.fromImage(image))
        except Exception:
            pass
        return self._placeholder("Video")

    def _placeholder(self, kind):
        target = QSize(152, 84)
        base = PAINT["card"] if self.theme_name == "dark" else TOKENS["light"]["surface"]
        canvas = QPixmap(target)
        canvas.fill(QColor(base))
        p = QPainter(canvas)
        p.setRenderHint(QPainter.Antialiasing)
        name = {"Audio": "waveform", "Folder": "folder", "Missing": "file"}.get(kind, "play" if kind == "Video" else "image")
        pix = icon_pixmap(name, TOKENS.get(self.theme_name, TOKENS["dark"])["accent"], 26)
        p.drawPixmap((target.width() - 26) // 2, 28, pix)
        p.end()
        return canvas

    # ------------------------------------------------------------------ render
    def _populate_tree(self):
        if not hasattr(self, "tree"):
            return
        self.tree.clear()
        sources = self._sources()
        root = QTreeWidgetItem(self.tree, [f"All media ({len(sources)})"])
        root.setData(0, Qt.UserRole, None)
        groups = {}
        for path in sources:
            folder = os.path.dirname(path)
            groups.setdefault(folder, []).append(path)
        for folder, items in sorted(groups.items()):
            label = os.path.basename(folder) or "Project root"
            child = QTreeWidgetItem(root, [f"{label} ({len(items)})"])
            child.setData(0, Qt.UserRole, folder)
        self.tree.expandAll()
        if self._folder_filter:
            for i in range(root.childCount()):
                child = root.child(i)
                if child.data(0, Qt.UserRole) == self._folder_filter:
                    self.tree.setCurrentItem(child)
                    break

    def _tree_clicked(self, item, *args):
        self._folder_filter = item.data(0, Qt.UserRole)
        self.populate_grid()

    def _type_changed(self):
        self._type_filter = self.type_combo.currentData()
        self.populate_grid()

    def _sort_changed(self):
        self._sort_mode = self.sort_combo.currentData()
        self.populate_grid()

    def _columns_for_width(self):
        width = self.scroll.viewport().width() if hasattr(self, "scroll") else 0
        if width <= 0:
            return 3
        return max(1, (width + 12) // 180)

    def populate_grid(self):
        self._populate_tree()
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.cards = []
        self._columns = self._columns_for_width()
        sources = self._visible_sources()
        visible = set(sources)
        self.selected_paths = [p for p in self.selected_paths if p in visible]
        if self.selected_path not in visible:
            self.selected_path = self.selected_paths[-1] if self.selected_paths else None
        if not self.selected_paths:
            self._selection_anchor = None
            self.inspector.setVisible(False)
        total = len(self._sources())
        self.count_lbl.setText(f"{len(sources)} of {total} assets" if len(sources) != total else f"{total} assets")

        if not sources:
            empty = QLabel(
                "No media yet.\nAdd files or drop them here to build the asset board."
                if total == 0 else "No assets match the current search and filters.")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            empty.setWordWrap(True)
            self.grid_layout.addWidget(empty, 0, 0, 1, max(1, self._columns))
            return

        self.grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        for idx, path in enumerate(sources):
            info = self._info(path)
            card = AssetCard(info, idx, info["thumb"], self.theme_name)
            card.selected.connect(self.on_asset_selected)
            card.reordered.connect(self.reorder_assets)
            card.removeRequested.connect(self.remove_asset)
            card.revealRequested.connect(self.reveal)
            card.set_selected(path in self.selected_paths)
            self.cards.append(card)
            self.grid_layout.addWidget(card, idx // self._columns, idx % self._columns)
        if self.selected_path in {card.path for card in self.cards}:
            self._cursor_index = [card.path for card in self.cards].index(self.selected_path)
        else:
            self._cursor_index = -1
        if self.selected_paths and self.inspector.isVisible():
            self._render_inspector()

    def _toggle_tree(self):
        visible = self.btn_tree.isChecked()
        self.tree_pane.setVisible(visible)
        inspector_w = 268 if self.inspector.isVisible() else 0
        tree_w = 180 if visible else 0
        self.splitter.setSizes(
            [tree_w, max(200, self.splitter.width() - tree_w - inspector_w), inspector_w])
        QTimer.singleShot(0, self._relayout)

    def _relayout(self):
        if not hasattr(self, "scroll"):
            return
        columns = self._columns_for_width()
        if columns != self._columns:
            self.populate_grid()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "scroll"):
            QTimer.singleShot(0, self._relayout)

    # ------------------------------------------------------------------ selection
    def on_asset_selected(self, asset, modifiers=None):
        path = asset["path"]
        mods = modifiers if modifiers is not None else Qt.NoModifier
        ctrl = bool(mods & (Qt.ControlModifier | Qt.MetaModifier))
        shift = bool(mods & Qt.ShiftModifier)
        visible = [card.path for card in self.cards]
        if path in visible:
            self._cursor_index = visible.index(path)

        if shift and self._selection_anchor in visible:
            start = visible.index(self._selection_anchor)
            end = visible.index(path)
            self.selected_paths = visible[min(start, end):max(start, end) + 1]
        elif ctrl:
            if path in self.selected_paths:
                self.selected_paths.remove(path)
            else:
                self.selected_paths.append(path)
            self._selection_anchor = path
        else:
            self.selected_paths = [path]
            self._selection_anchor = path

        if path in self.selected_paths:
            self.selected_path = path
        else:
            self.selected_path = self.selected_paths[-1] if self.selected_paths else None
        self._apply_selection()
        self.setFocus(Qt.MouseFocusReason)

    def _apply_selection(self):
        selected = set(self.selected_paths)
        for card in self.cards:
            card.set_selected(card.path in selected)
        if not self.selected_paths:
            self.selected_path = None
            self.inspector.setVisible(False)
            QTimer.singleShot(0, self._relayout)
            return
        self._render_inspector()

    def _render_inspector(self):
        paths = self.selected_paths
        if not paths:
            return
        infos = [self._info(path) for path in paths]
        first = infos[0]
        self.preview.setPixmap(first["thumb"].scaled(240, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if len(paths) == 1:
            info = first
            self.insp_name.setText(info["name"])
            details = [info["type"]]
            if info["width"] and info["height"]:
                details.append(f"{info['width']} × {info['height']} px")
            if info["duration"]:
                details.append(f"Duration {fmt_duration(info['duration'])}")
            if info["fps"]:
                details.append(f"{info['fps']:.0f} fps")
            details.append(fmt_size(info["size"]))
            self.insp_meta.setText("  ·  ".join(details))
            self.insp_path.setText(info["path"])
            self.btn_reveal.setEnabled(True)
            self.btn_remove.setText("Remove")
        else:
            counts = {}
            for info in infos:
                counts[info["type"]] = counts.get(info["type"], 0) + 1
            type_text = ", ".join(
                f"{count} {kind.lower()}{'' if count == 1 else 's'}" for kind, count in counts.items())
            total = sum(info["size"] for info in infos)
            self.insp_name.setText(f"{len(paths)} assets selected")
            self.insp_meta.setText(f"{type_text}\n{fmt_size(total)} total")
            self.insp_path.setText("Remove unlinks the selected files from this project only.")
            self.btn_reveal.setEnabled(False)
            self.btn_remove.setText("Remove selected")
        self.inspector.setVisible(True)
        self.splitter.setSizes([180, max(200, self.splitter.width() - 448), 268])
        QTimer.singleShot(0, self._relayout)

    def _rubber_select(self, rect, modifiers):
        mods = modifiers if modifiers is not None else Qt.NoModifier
        ctrl = bool(mods & (Qt.ControlModifier | Qt.MetaModifier))
        shift = bool(mods & Qt.ShiftModifier)
        if rect.width() < 4 and rect.height() < 4:
            if not ctrl and not shift:
                self.hide_inspector()
            return
        paths = [card.path for card in self.cards if card.geometry().intersects(rect)]
        if not paths:
            if not ctrl and not shift:
                self.hide_inspector()
            return
        if ctrl or shift:
            paths = list(dict.fromkeys(self.selected_paths + paths))
        self.selected_paths = paths
        self.selected_path = paths[-1]
        self._selection_anchor = paths[0]
        self._cursor_index = [card.path for card in self.cards].index(paths[-1])
        self._apply_selection()
        self.setFocus(Qt.MouseFocusReason)

    def select_all_visible(self):
        paths = [card.path for card in self.cards]
        if not paths:
            return
        self.selected_paths = paths
        self.selected_path = paths[-1]
        self._selection_anchor = paths[0]
        self._cursor_index = len(paths) - 1
        self._apply_selection()
        self.setFocus(Qt.MouseFocusReason)

    def _move_selection(self, key, shift):
        if not self.cards:
            return
        if self._cursor_index < 0:
            self._cursor_index = 0
        else:
            step = {
                Qt.Key_Left: -1,
                Qt.Key_Right: 1,
                Qt.Key_Up: -self._columns,
                Qt.Key_Down: self._columns,
            }[key]
            self._cursor_index = max(0, min(len(self.cards) - 1, self._cursor_index + step))
        path = self.cards[self._cursor_index].path
        visible = [card.path for card in self.cards]
        if shift:
            anchor = self._selection_anchor if self._selection_anchor in visible else path
            start = visible.index(anchor)
            end = visible.index(path)
            self.selected_paths = visible[min(start, end):max(start, end) + 1]
        else:
            self.selected_paths = [path]
            self._selection_anchor = path
        self.selected_path = path
        self._apply_selection()
        self.scroll.ensureWidgetVisible(self.cards[self._cursor_index])
        self.setFocus(Qt.MouseFocusReason)

    def keyPressEvent(self, event):
        ctrl = bool(event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier))
        if ctrl and event.key() == Qt.Key_A:
            self.select_all_visible()
            event.accept()
            return
        if event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            self._move_selection(event.key(), bool(event.modifiers() & Qt.ShiftModifier))
            event.accept()
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove_selected()
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.hide_inspector()
            event.accept()
            return
        super().keyPressEvent(event)

    def hide_inspector(self):
        self.inspector.setVisible(False)
        self.selected_path = None
        self.selected_paths = []
        self._selection_anchor = None
        self._cursor_index = -1
        for card in self.cards:
            card.set_selected(False)
        QTimer.singleShot(0, self._relayout)

    # ------------------------------------------------------------------ actions
    def import_media(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add media to project", "",
            "Media Files (*.mp4 *.avi *.mov *.mkv *.webm *.m4v *.mp3 *.wav *.aac *.flac *.png *.jpg *.jpeg *.webp *.bmp *.pdf)")
        if files:
            self.add_assets(files)

    def add_assets(self, files):
        current = self._sources()
        added = [f for f in files if os.path.isfile(f) and f not in current]
        if not added:
            return
        self.project.source_files = current + added
        kinds = {file_kind(p) for p in self.project.source_files}
        if kinds and kinds <= {"Image", "PDF"}:
            self.project.source_type = "comic"
        elif "Video" in kinds:
            self.project.source_type = "anime"
        self._info_cache.clear()
        self.assetsChanged.emit()
        self.populate_grid()
        self._populate_tree()

    def remove_selected(self):
        paths = list(self.selected_paths)
        if not paths and self.selected_path:
            paths = [self.selected_path]
        self.remove_assets(paths)

    def remove_asset(self, path):
        self.remove_assets([path] if path else [])

    def remove_assets(self, paths):
        sources = self._sources()
        source_abs = {os.path.abspath(p) for p in sources}
        paths = [p for p in dict.fromkeys(paths) if os.path.abspath(p) in source_abs]
        if not paths:
            return
        count = len(paths)
        if count == 1:
            title = "Remove asset"
            text = (
                f"Remove '{os.path.basename(paths[0])}' from the project?\n\n"
                "The file will not be deleted from disk.")
        else:
            names = "\n".join(f"- {os.path.basename(p)}" for p in paths[:6])
            if count > 6:
                names += f"\n- and {count - 6} more"
            title = f"Remove {count} assets"
            text = (
                f"Remove {count} assets from the project?\n\n{names}\n\n"
                "The files will not be deleted from disk.")
        choice = QMessageBox.question(
            self, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if choice != QMessageBox.Yes:
            return
        remove_abs = {os.path.abspath(p) for p in paths}
        self.project.source_files = [p for p in sources if os.path.abspath(p) not in remove_abs]
        self.selected_path = None
        self.selected_paths = []
        self._selection_anchor = None
        self.inspector.setVisible(False)
        self.assetsChanged.emit()
        self.populate_grid()

    def reorder_assets(self, source_path, target_path):
        sources = self._sources()
        if source_path not in sources or target_path not in sources:
            return
        src_idx = sources.index(source_path)
        tgt_idx = sources.index(target_path)
        sources.pop(src_idx)
        sources.insert(tgt_idx, source_path)
        self.project.source_files = sources
        self.assetsReordered.emit()
        self.populate_grid()

    def reveal(self, path):
        if not path:
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def refresh(self):
        self._info_cache.clear()
        self.populate_grid()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self.add_assets(files)
            event.acceptProposedAction()

    # ------------------------------------------------------------------ theme
    def update_theme(self, theme: str):
        self.theme_name = theme
        self._info_cache.clear()
        t = TOKENS.get(theme, TOKENS["dark"])
        self.setStyleSheet(f"""
            QWidget#assetTreePane {{
                background-color: {t["panel"]};
                border-right: 1px solid {t["border"]};
            }}
            QWidget#assetCenterPane {{ background: transparent; }}
            QLineEdit#assetSearch {{ max-width: 230px; }}
            QTreeWidget {{
                background: transparent; border: none; color: {t["text"]};
            }}
            QTreeWidget::item {{
                padding: 5px 4px; border-radius: 5px; color: {t["muted"]};
            }}
            QTreeWidget::item:selected {{
                background: {t["card_hover"]}; color: {t["accent"]};
            }}
            QTreeWidget::item:hover {{ background: {t["card"]}; }}
        """)
        self.search.setStyleSheet(f"""
            QLineEdit {{
                background: {t["card"]}; color: {t["text"]}; border: 1px solid {t["border"]};
                border-radius: 7px; padding: 6px 9px;
            }}
            QLineEdit:focus {{ border-color: {t["accent"]}; }}
        """)
        self.btn_refresh.setIcon(icon("refresh", t["muted"], 15))
        self.btn_tree.setIcon(icon("panel", t["muted"], 15))
        self.insp_name.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['text']}; background: transparent;")
        self.insp_meta.setStyleSheet(f"font-size: 10px; color: {t['muted']}; background: transparent;")
        self.insp_path.setStyleSheet(f"font-size: 9px; color: {t['muted']}; background: transparent;")
        self.preview.setStyleSheet(f"""
            QLabel {{
                background: {t["card"]}; border: 1px dashed {t["border"]};
                border-radius: 7px; color: {t["muted"]};
            }}
        """)
        self.btn_add.setIcon(icon("plus", PAINT["paper"], 14))
        self.grid_container.update_theme(theme)
        for card in self.cards:
            card.update_theme(theme)
        self.populate_grid()
