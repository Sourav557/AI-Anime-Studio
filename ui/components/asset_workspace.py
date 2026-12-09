"""Virtualized asset workspace and timeline drag payload."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QAbstractListModel, QEvent, QModelIndex, QMimeData, QPoint, QRect,
    QSize, Qt, QUrl, Signal,
)
from PySide6.QtGui import QColor, QCursor, QDrag, QMovie, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QAbstractItemView, QLabel, QLineEdit, QListView, QStyle,
    QStyledItemDelegate, QTabBar, QVBoxLayout, QWidget,
)

from core.assets.registry import AssetRegistry
from core.assets.schema import AssetDefinition

ASSET_MIME = "application/x-anime-ai-asset"
TYPE_COLORS = {"title": "#7c5cff", "transition": "#22d3ee",
               "overlay": "#f59e0b", "lut": "#34d399"}


class AssetModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: List[AssetDefinition] = []

    def set_assets(self, assets: List[AssetDefinition]) -> None:
        self.beginResetModel()
        self.rows = list(assets)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        asset = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return asset.name
        if role == Qt.UserRole:
            return asset
        if role == Qt.ToolTipRole:
            return f"{asset.name}\n{asset.category}\n{asset.pack_name}"
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.NoItemFlags
        return (Qt.ItemIsEnabled | Qt.ItemIsSelectable
                | Qt.ItemIsDragEnabled)

    def mimeTypes(self):
        return [ASSET_MIME, "text/plain"]

    def mimeData(self, indexes):
        data = QMimeData()
        if indexes:
            asset = self.rows[indexes[0].row()]
            data.setData(ASSET_MIME, json.dumps(
                {"id": asset.id}).encode("utf-8"))
            data.setText(asset.id)
        return data


class AssetDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmaps = {}

    def sizeHint(self, option, index) -> QSize:
        return QSize(126, 100)

    def _thumbnail(self, asset):
        path = asset.file("thumbnail")
        if not path or not __import__("os").path.exists(path):
            return None
        pixmap = self._pixmaps.get(path)
        if pixmap is None:
            pixmap = QPixmap(path)
            self._pixmaps[path] = pixmap
        return pixmap

    def paint(self, painter: QPainter, option, index) -> None:
        asset = index.data(Qt.UserRole)
        if asset is None:
            return
        painter.save()
        rect = option.rect.adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#24243a" if selected else "#181824"))
        painter.setPen(QPen(QColor("#7c5cff" if selected else "#2d2d42"), 1))
        painter.drawRoundedRect(rect, 6, 6)
        accent = QColor(TYPE_COLORS.get(asset.type, "#555566"))
        painter.fillRect(rect.left() + 1, rect.top() + 1,
                         rect.width() - 2, 4, accent)
        image = self._thumbnail(asset)
        if image is not None:
            target = QRect(rect.left() + 4, rect.top() + 7,
                           rect.width() - 8, 62)
            painter.drawPixmap(target, image)
            painter.setPen(QColor("#e8e8f0"))
            painter.setFont(option.font)
            painter.drawText(rect.left() + 6, rect.top() + 82,
                             asset.name[:18])
            painter.setPen(QColor("#8b8b9e"))
            painter.drawText(rect.left() + 6, rect.top() + 95,
                             f"{asset.type}  {asset.duration:.1f}s")
        else:
            painter.setPen(accent)
            painter.setFont(option.font)
            painter.drawText(rect.left() + 7, rect.top() + 20,
                             asset.type.upper())
            painter.setPen(QColor("#e8e8f0"))
            painter.drawText(rect.left() + 7, rect.top() + 40,
                             asset.name[:18])
        painter.restore()


class AssetView(QListView):
    def startDrag(self, actions):
        index = self.currentIndex()
        if not index.isValid():
            return
        asset = index.data(Qt.UserRole)
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData([index]))
        path = asset.file("thumbnail") if asset else ""
        if path and __import__("os").path.exists(path):
            drag.setPixmap(QPixmap(path).scaled(
                126, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        drag.exec(Qt.CopyAction)


class AssetWorkspace(QWidget):
    assetActivated = Signal(object)

    def __init__(self, registry: AssetRegistry | None = None, parent=None):
        super().__init__(parent)
        self.registry = registry or AssetRegistry()
        self.model = AssetModel(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._type = ""
        self.category_tabs = QTabBar()
        self.category_tabs.setExpanding(False)
        self.category_tabs.setDrawBase(False)
        for label, kind in (("All", ""), ("Titles", "title"),
                            ("Transitions", "transition"),
                            ("Overlays", "overlay"), ("LUTs", "lut")):
            self.category_tabs.addTab(label)
        self.category_tabs.currentChanged.connect(self._category_changed)
        layout.addWidget(self.category_tabs)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search asset packs...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)
        self.view = AssetView()
        self.view.setModel(self.model)
        self.view.setItemDelegate(AssetDelegate(self.view))
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setUniformItemSizes(True)
        self.view.setSpacing(4)
        self.view.setGridSize(QSize(132, 108))
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragOnly)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.doubleClicked.connect(self._activate)
        self.view.setMouseTracking(True)
        self.view.entered.connect(self._show_preview)
        self.view.viewport().installEventFilter(self)
        self._preview = QWidget(None, Qt.ToolTip)
        self._preview.setAttribute(Qt.WA_ShowWithoutActivating)
        self._preview.setStyleSheet(
            "QWidget { background:#0b0b0f; border:1px solid #4c3fb3; }")
        self._preview.resize(320, 190)
        preview_layout = QVBoxLayout(self._preview)
        preview_layout.setContentsMargins(2, 2, 2, 2)
        self._video_widget = QVideoWidget()
        preview_layout.addWidget(self._video_widget)
        self._video = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._audio.setVolume(0.0)
        self._video.setAudioOutput(self._audio)
        self._video.setVideoOutput(self._video_widget)
        self._gif_label = QLabel()
        self._gif_label.hide()
        preview_layout.addWidget(self._gif_label)
        self.view.setStyleSheet(
            "QLineEdit, QComboBox { background:#181824; color:#f0f0f8;"
            " border:1px solid #2d2d42; border-radius:6px; padding:5px; }"
            "QListView { background:#101018; color:#e8e8f0;"
            " border:1px solid #2a2a3d; border-radius:6px; }")
        layout.addWidget(self.view, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.registry.assets(
            asset_type=self._type,
            query=self.search.text().strip())
        self.model.set_assets(rows[:200])

    def _category_changed(self, index: int) -> None:
        kinds = ("", "title", "transition", "overlay", "lut")
        self._type = kinds[index] if 0 <= index < len(kinds) else ""
        self.refresh()

    def set_kind(self, kind: str) -> None:
        kinds = ("", "title", "transition", "overlay", "lut")
        self._type = kind
        if kind in kinds:
            self.category_tabs.blockSignals(True)
            self.category_tabs.setCurrentIndex(kinds.index(kind))
            self.category_tabs.blockSignals(False)
        self.refresh()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Leave, QEvent.Hide):
            self._hide_preview()
        return super().eventFilter(watched, event)

    def _hide_preview(self) -> None:
        self._video.stop()
        self._video.setSource(QUrl())
        self._gif_label.hide()
        self._preview.hide()

    def _show_preview(self, index) -> None:
        asset = index.data(Qt.UserRole) if index.isValid() else None
        video_path = asset.file("preview_video") if asset is not None else ""
        gif_path = asset.file("preview") if asset is not None else ""
        if video_path and __import__("os").path.exists(video_path):
            self._gif_label.hide()
            self._video_widget.show()
            self._video.setSource(QUrl.fromLocalFile(video_path))
            self._video.play()
        elif gif_path and __import__("os").path.exists(gif_path):
            self._video_widget.hide()
            movie = QMovie(gif_path)
            movie.setScaledSize(QSize(300, 170))
            self._gif_label.setMovie(movie)
            movie.start()
            self._gif_label.show()
        else:
            self._hide_preview()
            return
        self._preview.move(QCursor.pos() + QPoint(18, 18))
        self._preview.show()

    def _activate(self, index) -> None:
        asset = index.data(Qt.UserRole)
        if asset is not None:
            self.assetActivated.emit(asset)
