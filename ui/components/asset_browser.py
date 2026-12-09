"""Local asset-pack browser."""
from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from core.assets.application import apply_asset
from core.assets.registry import AssetRegistry
from core.assets.schema import AssetDefinition


class AssetBrowserDialog(QDialog):
    """Browse, preview and select an installed asset."""

    def __init__(self, registry: AssetRegistry, parent=None):
        super().__init__(parent)
        self.registry = registry
        self.asset: Optional[AssetDefinition] = None
        self.params: Dict[str, Any] = {}
        self.setWindowTitle("Asset Library")
        self.resize(920, 560)
        self.setStyleSheet("""
            QDialog { background:#0f0f18; color:#e8e8f0; }
            QLabel { color:#c8c8d8; }
            QLineEdit, QComboBox, QDoubleSpinBox {
                background:#181824; color:#f0f0f8;
                border:1px solid #2d2d42; border-radius:6px; padding:6px;
            }
            QListWidget {
                background:#12121d; color:#e8e8f0;
                border:1px solid #2d2d42; border-radius:6px;
            }
            QListWidget::item { padding:6px; }
            QListWidget::item:selected { background:#4c3fb3; color:white; }
            QPushButton {
                background:#242438; color:#f0f0f8;
                border:1px solid #3a3a55; border-radius:6px; padding:7px 14px;
            }
            QPushButton:hover { background:#35355a; }
        """)
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search titles, transitions, overlays...")
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        self.kind = QComboBox()
        self.kind.addItem("All assets", "")
        for kind in ("title", "transition", "overlay", "sticker", "lut",
                     "effect", "audio", "template"):
            self.kind.addItem(kind.title(), kind)
        self.kind.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.kind)
        import_button = QPushButton("Import pack...")
        import_button.clicked.connect(self._import_pack)
        top.addWidget(import_button)
        root.addLayout(top)

        splitter = QSplitter()
        self.list = QListWidget()
        self.list.setMinimumWidth(330)
        self.list.currentItemChanged.connect(self._selection_changed)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        splitter.addWidget(self.list)
        side = QWidget()
        form = QVBoxLayout(side)
        self.preview = QLabel("Select an asset")
        self.preview.setWordWrap(True)
        self.preview.setAlignment(Qt.AlignTop)
        self.preview.setMinimumHeight(150)
        form.addWidget(self.preview)
        self.thumb = QLabel()
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setMinimumHeight(160)
        form.addWidget(self.thumb)
        form.addWidget(QLabel("Preview / parameters"))
        form.addWidget(QLabel("Text"))
        self.text = QLineEdit()
        self.text.setPlaceholderText("Title text")
        form.addWidget(self.text)
        form.addWidget(QLabel("Duration"))
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.1, 120.0)
        self.duration.setSuffix(" s")
        form.addWidget(self.duration)
        form.addWidget(QLabel("Opacity"))
        self.opacity = QDoubleSpinBox()
        self.opacity.setRange(0.0, 1.0)
        self.opacity.setSingleStep(0.05)
        self.opacity.setValue(0.9)
        form.addWidget(self.opacity)
        splitter.addWidget(side)
        splitter.setSizes([400, 500])
        root.addWidget(splitter, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _import_pack(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import asset pack", "", "Asset packs (*.zip)")
        if not path:
            return
        try:
            from core.assets.installer import install_pack
            pack_id = install_pack(path, str(self.registry.root))
            self.registry.refresh()
            self.refresh()
            self.preview.setText(f"Installed pack: {pack_id}")
        except Exception as exc:
            self.preview.setText(f"Import failed: {exc}")

    def refresh(self) -> None:
        current = self.asset.id if self.asset else ""
        self.list.clear()
        try:
            rows = self.registry.assets(
                asset_type=self.kind.currentData() or "",
                query=self.search.text().strip())
        except Exception as exc:
            self.preview.setText(f"Asset index error:\n{exc}")
            return
        for asset in rows:
            label = f"{asset.name}   ·   {asset.category}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, asset.id)
            self.list.addItem(item)
            if asset.id == current:
                self.list.setCurrentItem(item)
        if rows and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)

    def _selection_changed(self, item, _previous) -> None:
        if item is None:
            return
        asset = self.registry.get(str(item.data(Qt.UserRole)))
        self.asset = asset
        if asset is None:
            return
        self.preview.setText(
            f"<b>{asset.name}</b><br>{asset.category}<br>"
            f"Pack: {asset.pack_name} {asset.pack_version}<br>"
            f"Type: {asset.type}<br>Duration: {asset.duration:.2f}s")
        thumb = asset.file("thumbnail")
        if thumb and __import__("os").path.exists(thumb):
            pixmap = QPixmap(thumb)
            self.thumb.setPixmap(pixmap.scaled(
                320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.thumb.clear()
        self.duration.setValue(asset.duration)
        values = asset.item.get("render", {}) or {}
        self.text.setText(str(values.get("text", asset.name)))
        self.opacity.setValue(float(values.get("opacity", 0.9)))

    def _accept(self) -> None:
        if self.asset is None:
            return
        if self.asset.type == "title":
            self.params["text"] = self.text.text().strip() or self.asset.name
        self.params["duration"] = self.duration.value()
        self.params["opacity"] = self.opacity.value()
        self.accept()

    def selected(self):
        return self.asset, dict(self.params)


class AssetBrowserPanel(QWidget):
    """Reusable embedded browser for future dock integration."""

    def __init__(self, registry: AssetRegistry, parent=None):
        super().__init__(parent)
        self.dialog = AssetBrowserDialog(registry, self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.dialog)
