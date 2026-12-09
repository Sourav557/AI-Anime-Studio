"""Virtualized asset workspace and timeline drag payload."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QAbstractListModel, QModelIndex, QMimeData, QPoint, QRect, QSize, Qt,
    Signal,
)
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QLineEdit, QListView, QStyle,
    QStyledItemDelegate, QVBoxLayout, QWidget,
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
    def sizeHint(self, option, index) -> QSize:
        return QSize(126, 84)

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
        painter.setPen(accent)
        painter.setFont(option.font)
        painter.drawText(rect.left() + 7, rect.top() + 18,
                         asset.type.upper())
        painter.setPen(QColor("#e8e8f0"))
        painter.drawText(rect.left() + 7, rect.top() + 35,
                         asset.name[:18])
        painter.setPen(QColor("#8b8b9e"))
        painter.drawText(rect.left() + 7, rect.top() + 51,
                         asset.category[:20])
        painter.drawText(rect.left() + 7, rect.top() + 68,
                         f"{asset.duration:.1f}s")
        painter.restore()


class AssetWorkspace(QWidget):
    assetActivated = Signal(object)

    def __init__(self, registry: AssetRegistry | None = None, parent=None):
        super().__init__(parent)
        self.registry = registry or AssetRegistry()
        self.model = AssetModel(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search asset packs...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)
        self.kind = QComboBox()
        self.kind.addItem("All assets", "")
        for kind in ("title", "transition", "overlay", "lut"):
            self.kind.addItem(kind.title(), kind)
        self.kind.currentIndexChanged.connect(self.refresh)
        layout.addWidget(self.kind)
        self.view = QListView()
        self.view.setModel(self.model)
        self.view.setItemDelegate(AssetDelegate(self.view))
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setUniformItemSizes(True)
        self.view.setSpacing(4)
        self.view.setGridSize(QSize(130, 92))
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragOnly)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.doubleClicked.connect(self._activate)
        self.view.setStyleSheet(
            "QLineEdit, QComboBox { background:#181824; color:#f0f0f8;"
            " border:1px solid #2d2d42; border-radius:6px; padding:5px; }"
            "QListView { background:#101018; color:#e8e8f0;"
            " border:1px solid #2a2a3d; border-radius:6px; }")
        layout.addWidget(self.view, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.registry.assets(
            asset_type=self.kind.currentData() or "",
            query=self.search.text().strip())
        self.model.set_assets(rows[:200])

    def _activate(self, index) -> None:
        asset = index.data(Qt.UserRole)
        if asset is not None:
            self.assetActivated.emit(asset)
