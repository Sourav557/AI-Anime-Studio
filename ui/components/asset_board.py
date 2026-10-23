"""Asset Board widget with polished card padding, elided text, subtle scroll area border, and 4xN grid wrapping."""
import os
from PySide6.QtCore import Qt, Signal, QMimeData, QRect
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QGridLayout, QFrame, QSplitter, QTreeWidget, QTreeWidgetItem
)
from PySide6.QtGui import QPixmap, QDrag, QFontMetrics
from ui.theme.tokens import TOKENS

class DraggableThumbnailCard(QFrame):
    cardSelected = Signal(object)
    cardReordered = Signal(int, int)

    def __init__(self, asset_data, index, theme="dark", parent=None):
        super().__init__(parent)
        self.asset_data = asset_data
        self.index = index
        self.theme_name = theme
        self.setFixedSize(160, 190)
        self.setCursor(Qt.PointingHandCursor)
        self.setAcceptDrops(True)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.img_lbl = QLabel()
        self.img_lbl.setFixedSize(140, 115)
        self.img_lbl.setAlignment(Qt.AlignCenter)
        path = self.asset_data.get("path", "")
        pixmap = QPixmap(path) if path else QPixmap()
        if not pixmap.isNull():
            self.img_lbl.setPixmap(pixmap.scaled(140, 115, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.img_lbl.setText("🖼 Panel")
            self.img_lbl.setStyleSheet("background-color: #222; border-radius: 4px; color: #888;")

        layout.addWidget(self.img_lbl)

        name_str = os.path.basename(path) if path else f"Panel {self.index + 1}"
        self.full_name = name_str
        self.lbl_name = QLabel()
        self.lbl_name.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_name)

        self.update_theme(self.theme_name)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        fm = QFontMetrics(self.lbl_name.font())
        elided = fm.elidedText(self.full_name, Qt.ElideMiddle, 130)
        self.lbl_name.setText(elided)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {c['bg_surface']};
                border: 1px solid {c['border']};
                border-radius: 8px;
            }}
            QFrame:hover {{
                background-color: {c['bg_elevated']};
                border: 1px solid {c['accent']};
            }}
        """)
        self.lbl_name.setStyleSheet(f"font-size: 11px; color: {c['text_primary']}; border: none; background: transparent;")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.cardSelected.emit(self.asset_data)
            drag = QDrag(self)
            mime = QMimeData()
            mime.setText(str(self.index))
            drag.setMimeData(mime)
            drag.exec(Qt.MoveAction)
        super().mousePressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        source_idx = int(event.mimeData().text())
        target_idx = self.index
        if source_idx != target_idx:
            self.cardReordered.emit(source_idx, target_idx)
        event.acceptProposedAction()


class AssetBoardView(QWidget):
    assetsReordered = Signal()

    def __init__(self, project, theme="dark", parent=None):
        super().__init__(parent)
        self.project = project
        self.theme_name = theme
        self.selected_asset = None
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        # Left Column (250px): Folder Tree
        self.left_pane = QWidget()
        l_layout = QVBoxLayout(self.left_pane)
        l_layout.setContentsMargins(12, 12, 12, 12)
        l_layout.setSpacing(10)

        self.lbl_tree_title = QLabel("Project Folders")
        l_layout.addWidget(self.lbl_tree_title)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.populate_tree()
        l_layout.addWidget(self.tree)
        splitter.addWidget(self.left_pane)

        # Center Area: Thumbnail Grid
        self.center_pane = QWidget()
        c_layout = QVBoxLayout(self.center_pane)
        c_layout.setContentsMargins(12, 12, 12, 12)
        c_layout.setSpacing(10)

        c_layout.addWidget(QLabel("<b>Asset Grid (Drag & Drop to Reorder Panels)</b>"))

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(16)
        self.scroll_area.setWidget(self.grid_container)
        c_layout.addWidget(self.scroll_area)
        splitter.addWidget(self.center_pane)

        # Right Column (Inspector): Metadata
        self.right_pane = QWidget()
        r_layout = QVBoxLayout(self.right_pane)
        r_layout.setContentsMargins(12, 12, 12, 12)
        r_layout.setSpacing(10)

        self.lbl_insp_title = QLabel("Asset Inspector")
        self.lbl_insp_title.setStyleSheet("font-size: 14px; font-weight: bold;")
        r_layout.addWidget(self.lbl_insp_title)

        self.lbl_meta = QLabel("Select an asset to inspect metadata.")
        self.lbl_meta.setWordWrap(True)
        r_layout.addWidget(self.lbl_meta)
        r_layout.addStretch()

        splitter.addWidget(self.right_pane)
        splitter.setSizes([240, 720, 280])

        main_layout.addWidget(splitter)
        self.populate_grid()
        self.update_theme(self.theme_name)

    def populate_tree(self):
        if not hasattr(self, "tree"):
            return
        self.tree.clear()
        root = QTreeWidgetItem(self.tree, ["Project Root"])
        sources = getattr(self.project, "source_files", [])
        if not sources:
            QTreeWidgetItem(root, ["No source files"])
        folders = {}
        for path in sources:
            folder = os.path.basename(os.path.dirname(path)) or "Source"
            if folder not in folders:
                folders[folder] = QTreeWidgetItem(root, [folder])
            QTreeWidgetItem(folders[folder], [os.path.basename(path)])
        self.tree.expandAll()

    def populate_grid(self):
        self.populate_tree()
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        sources = getattr(self.project, "source_files", [])
        if not sources:
            empty = QLabel("No assets yet.\nImport media to populate the asset board.")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            self.grid_layout.addWidget(empty, 0, 0)
            return

        for idx, src in enumerate(sources):
            asset = {"path": src if os.path.exists(src) else ""}
            card = DraggableThumbnailCard(asset, idx, theme=self.theme_name)
            card.cardSelected.connect(self.on_asset_selected)
            card.cardReordered.connect(self.reorder_assets)

            row = idx // 4
            col = idx % 4
            self.grid_layout.addWidget(card, row, col)

    def on_asset_selected(self, asset_data):
        self.selected_asset = asset_data
        path = asset_data.get("path", "")
        name = os.path.basename(path) if path else "Unavailable asset"
        size = "unknown"
        if path and os.path.isfile(path):
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                size = f"{pixmap.width()} x {pixmap.height()} px"
        self.lbl_meta.setText(
            f"<b>File:</b> {name}\n<b>Path:</b> {path or '—'}\n<b>Dimensions:</b> {size}")

    def reorder_assets(self, source_idx, target_idx):
        sources = getattr(self.project, "source_files", [])
        if not sources:
            return

        item = sources.pop(source_idx)
        sources.insert(target_idx, item)
        self.project.source_files = sources
        self.populate_grid()
        self.assetsReordered.emit()

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"background-color: {c['bg_base']};")
        self.left_pane.setStyleSheet(f"background-color: {c['bg_elevated']}; border-right: 1px solid {c['border']};")
        self.center_pane.setStyleSheet(f"background-color: {c['bg_base']};")
        self.right_pane.setStyleSheet(f"background-color: {c['bg_surface']}; border-left: 1px solid {c['border']};")

        self.scroll_area.setStyleSheet(f"QScrollArea {{ background-color: {c['bg_base']}; border: 1px solid {c['border']}; border-radius: 6px; }}")

        self.lbl_tree_title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_insp_title.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_meta.setStyleSheet(f"font-size: 12px; color: {c['text_secondary']}; line-height: 140%;")
        self.tree.setStyleSheet(f"background-color: {c['bg_elevated']}; color: {c['text_primary']}; border: none;")

        for i in range(self.grid_layout.count()):
            w = self.grid_layout.itemAt(i).widget()
            if isinstance(w, DraggableThumbnailCard):
                w.update_theme(theme)
