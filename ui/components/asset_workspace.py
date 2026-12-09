"""Persistent asset workspace embedded beside the media library."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget,
)

from core.assets.registry import AssetRegistry


class AssetWorkspace(QWidget):
    assetActivated = Signal(object)

    def __init__(self, registry: AssetRegistry | None = None, parent=None):
        super().__init__(parent)
        self.registry = registry or AssetRegistry()
        self._assets = {}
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
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        self.list.setSpacing(6)
        self.list.setIconSize(QSize(150, 84))
        self.list.setGridSize(QSize(174, 122))
        self.list.setUniformItemSizes(True)
        self.list.setWordWrap(True)
        self.setStyleSheet(
            "QLineEdit, QComboBox { background:#181824; color:#f0f0f8;"
            " border:1px solid #2d2d42; border-radius:6px; padding:5px; }"
            "QListWidget { background:#101018; color:#e8e8f0;"
            " border:1px solid #2a2a3d; border-radius:6px; }"
            "QListWidget::item { padding:3px; border-radius:6px; }"
            "QListWidget::item:selected { background:#4c3fb3; color:white; }")
        self.list.itemDoubleClicked.connect(self._activate)
        layout.addWidget(self.list, 1)
        self.refresh()

    def _icon(self, asset) -> QPixmap:
        pixmap = QPixmap(150, 84)
        pixmap.fill(QColor("#181824"))
        painter = QPainter(pixmap)
        colors = {"title": "#7c5cff", "transition": "#22d3ee",
                  "overlay": "#f59e0b", "lut": "#34d399"}
        accent = QColor(colors.get(asset.type, "#555566"))
        painter.fillRect(0, 0, 150, 6, accent)
        painter.setPen(accent)
        painter.drawText(10, 24, asset.type.upper())
        painter.setPen(QColor("#e8e8f0"))
        painter.drawText(10, 46, asset.name[:20])
        painter.setPen(QColor("#8b8b9e"))
        painter.drawText(10, 65, asset.category[:24])
        painter.drawText(10, 80, f"{asset.duration:.1f}s")
        painter.end()
        return pixmap

    def refresh(self) -> None:
        self.list.clear()
        self._assets = {}
        rows = self.registry.assets(
            asset_type=self.kind.currentData() or "",
            query=self.search.text().strip())
        for asset in rows[:200]:
            item = QListWidgetItem(self._icon(asset), "")
            item.setData(Qt.UserRole, asset.id)
            item.setSizeHint(QSize(166, 100))
            self.list.addItem(item)
            self._assets[asset.id] = asset

    def _activate(self, item) -> None:
        asset = self._assets.get(str(item.data(Qt.UserRole)))
        if asset is not None:
            self.assetActivated.emit(asset)
