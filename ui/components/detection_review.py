"""Visual review of detected panels, shots, analysis and narration."""
import hashlib
import json
import os
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QRectF, QTimer, Signal, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QImage, QPainter, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QGraphicsScene, QGraphicsView, QGraphicsPixmapItem, QGraphicsRectItem,
    QGraphicsSimpleTextItem, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QSlider, QSpinBox, QSplitter, QTextEdit,
    QVBoxLayout, QWidget,
)

from core.perception.dialogue import bubble_boxes, trim_panel_bbox
from core.perception.trim import trim_white_bbox
from core.project import Project, Segment, Visual
from ui.theme.tokens import TOKENS, PAINT


class ZoomView(QGraphicsView):
    stepRequested = Signal(int)
    drawRequested = Signal(QRectF)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.draw_mode = False
        self._draw_start = None
        self._preview = None

    def set_draw_mode(self, enabled):
        self.draw_mode = enabled
        self.setDragMode(QGraphicsView.NoDrag if enabled else QGraphicsView.ScrollHandDrag)
        self.viewport().setCursor(Qt.CrossCursor if enabled else Qt.ArrowCursor)

    def _panel_at(self, point):
        item = self.itemAt(point)
        while item is not None:
            if isinstance(item, EditablePanelBox):
                return item
            item = item.parentItem()
        return None

    def mousePressEvent(self, event):
        if self.draw_mode and event.button() == Qt.LeftButton:
            # Clicking an existing panel must reach its move/resize handles.
            if self._panel_at(event.pos()) is not None:
                super().mousePressEvent(event)
                return
            self._draw_start = self.mapToScene(event.pos())
            self._preview = QGraphicsRectItem(QRectF(self._draw_start, self._draw_start))
            self._preview.setPen(QPen(QColor(PAINT["accent"]), 3))
            self._preview.setBrush(QColor(124, 92, 255, 40))
            self.scene().addItem(self._preview)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.draw_mode and self._draw_start is not None and self._preview is not None:
            point = self.mapToScene(event.pos())
            self._preview.setRect(QRectF(self._draw_start, point).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.draw_mode and self._draw_start is not None and self._preview is not None:
            rect = self._preview.rect().normalized()
            self.scene().removeItem(self._preview)
            self._preview = None
            self._draw_start = None
            if rect.width() >= 20 and rect.height() >= 20:
                self.drawRequested.emit(rect)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
            self.scale(factor, factor)
        else:
            bar = self.verticalScrollBar()
            if bar.maximum() > bar.minimum():
                bar.setValue(bar.value() - event.angleDelta().y())
        event.accept()


class EditablePanelBox(QGraphicsRectItem):
    """A panel rectangle that can be selected, moved and resized on the page."""

    HANDLE = 12

    def __init__(self, rect, bounds, segment, accent, on_changed):
        super().__init__(rect)
        self.bounds = QRectF(bounds)
        self.segment = segment
        self.accent = accent
        self.on_changed = on_changed
        self._mode = None
        self._start_scene = None
        self._start_rect = None
        self._start_pos = None
        self._corner = None
        self.setFlag(QGraphicsRectItem.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(2)

    def _corner_at(self, point):
        r = self.rect()
        t = self.HANDLE
        corners = {
            "tl": QRectF(r.left() - t, r.top() - t, t * 2, t * 2),
            "tr": QRectF(r.right() - t, r.top() - t, t * 2, t * 2),
            "bl": QRectF(r.left() - t, r.bottom() - t, t * 2, t * 2),
            "br": QRectF(r.right() - t, r.bottom() - t, t * 2, t * 2),
            "t": QRectF(r.center().x() - t, r.top() - t, t * 2, t * 2),
            "b": QRectF(r.center().x() - t, r.bottom() - t, t * 2, t * 2),
            "l": QRectF(r.left() - t, r.center().y() - t, t * 2, t * 2),
            "r": QRectF(r.right() - t, r.center().y() - t, t * 2, t * 2),
        }
        for name, area in corners.items():
            if area.contains(point):
                return name
        return None

    def hoverMoveEvent(self, event):
        name = self._corner_at(event.pos()) if self.isSelected() else None
        if name in ("tl", "br"):
            self.setCursor(Qt.SizeFDiagCursor)
        elif name in ("tr", "bl"):
            self.setCursor(Qt.SizeBDiagCursor)
        elif name in ("l", "r"):
            self.setCursor(Qt.SizeHorCursor)
        elif name in ("t", "b"):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.setCursor(Qt.SizeAllCursor if self.isSelected() else Qt.ArrowCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        self.scene().clearSelection()
        self.setSelected(True)
        self._start_scene = event.scenePos()
        self._start_rect = QRectF(self.rect())
        self._start_pos = self.pos()
        self._corner = self._corner_at(event.pos())
        self._mode = "resize" if self._corner else "move"
        event.accept()

    def mouseMoveEvent(self, event):
        if self._mode is None:
            super().mouseMoveEvent(event)
            return
        scene = event.scenePos()
        if self._mode == "move":
            new_pos = self._start_pos + (scene - self._start_scene)
            x = max(0.0, min(new_pos.x(), self.bounds.width() - self.rect().width()))
            y = max(0.0, min(new_pos.y(), self.bounds.height() - self.rect().height()))
            self.setPos(x, y)
        else:
            dx = scene.x() - self._start_scene.x()
            dy = scene.y() - self._start_scene.y()
            left, top = self._start_pos.x(), self._start_pos.y()
            right = left + self._start_rect.width()
            bottom = top + self._start_rect.height()
            if "l" in self._corner:
                left += dx
            if "r" in self._corner:
                right += dx
            if "t" in self._corner:
                top += dy
            if "b" in self._corner:
                bottom += dy
            left = max(0.0, min(left, right - 20))
            top = max(0.0, min(top, bottom - 20))
            right = min(self.bounds.width(), max(right, left + 20))
            bottom = min(self.bounds.height(), max(bottom, top + 20))
            self.prepareGeometryChange()
            self.setPos(left, top)
            self.setRect(0, 0, right - left, bottom - top)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._mode is not None:
            bbox = [int(self.pos().x()), int(self.pos().y()),
                    int(self.rect().width()), int(self.rect().height())]
            self.segment.panel_bbox = bbox
            self._mode = None
            self.on_changed(self.segment, bbox)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(self.accent) if self.isSelected() else QColor(PAINT["accent_text"]),
                   4 if self.isSelected() else 3)
        painter.setPen(pen)
        painter.setBrush(QColor(124, 92, 255, 35) if self.isSelected()
                         else QColor(124, 92, 255, 10))
        painter.drawRect(self.rect())
        # Keep an inset outline visible when a panel touches the image edge.
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self.accent) if self.isSelected()
                            else QColor(PAINT["accent_text"]), 2, Qt.DashLine))
        painter.drawRect(self.rect().adjusted(5, 5, -5, -5))
        if self.isSelected():
            painter.setBrush(QColor(PAINT["paper"]))
            painter.setPen(QPen(QColor(self.accent), 2))
            t = self.HANDLE
            r = self.rect()
            for x, y in ((r.left(), r.top()), (r.center().x(), r.top()),
                         (r.right(), r.top()), (r.left(), r.center().y()),
                         (r.right(), r.center().y()), (r.left(), r.bottom()),
                         (r.center().x(), r.bottom()), (r.right(), r.bottom())):
                painter.drawRect(QRectF(x - t / 2, y - t / 2, t, t))


class BoxEditDialog(QDialog):
    def __init__(self, bbox, width, height, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Correct panel box")
        self.width_limit = max(1, width)
        self.height_limit = max(1, height)
        form = QFormLayout(self)
        self.x = QSpinBox()
        self.y = QSpinBox()
        self.w = QSpinBox()
        self.h = QSpinBox()
        for spin, maximum in ((self.x, width), (self.w, width),
                              (self.y, height), (self.h, height)):
            spin.setRange(0, maximum)
        x, y, w, h = bbox
        self.x.setValue(x)
        self.y.setValue(y)
        self.w.setValue(w)
        self.h.setValue(h)
        form.addRow("X", self.x)
        form.addRow("Y", self.y)
        form.addRow("Width", self.w)
        form.addRow("Height", self.h)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def value(self):
        x, y = self.x.value(), self.y.value()
        w = max(1, min(self.w.value(), self.width_limit - x))
        h = max(1, min(self.h.value(), self.height_limit - y))
        return [x, y, w, h]


class DetectionReviewDialog(QDialog):
    """Show every detected panel/shot on its original page or video frame."""

    def __init__(self, project: Project, theme="dark", parent=None):
        super().__init__(parent)
        self.project = project
        self.theme_name = theme
        self.groups = {}
        self.entries = []
        self.current_index = 0
        self.changed = False
        self.setWindowTitle("Detection Review")
        self.resize(1380, 840)
        self._build_groups()
        self._build_ui()
        self._apply_theme()
        self._populate_list()
        if self.entries:
            self._select_index(0)
        else:
            self._show_empty_source()

    @staticmethod
    def _normalized_source(segment):
        source = segment.source_path or segment.visual.file or segment.source_label
        return os.path.normcase(os.path.abspath(source)) if source else ""

    def _source_group(self, segment):
        source = segment.source_path or segment.visual.file or segment.source_label
        if segment.visual.type == "image":
            return os.path.dirname(os.path.normcase(os.path.abspath(source))) or source
        return source

    def _build_groups(self):
        for segment in self.project.segments:
            self.groups.setdefault(self._source_group(segment), []).append(segment)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)
        header = QHBoxLayout()
        title = QLabel("Detection Review")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        subtitle = QLabel(
            f"{len(self.project.segments)} segments · {len(self.groups)} source(s)")
        subtitle.setObjectName("pageSubtitle")
        header.addWidget(subtitle)
        header.addStretch()
        self.btn_prev = QPushButton("Previous")
        self.btn_prev.clicked.connect(lambda: self._step(-1))
        header.addWidget(self.btn_prev)
        self.btn_next = QPushButton("Next")
        self.btn_next.clicked.connect(lambda: self._step(1))
        header.addWidget(self.btn_next)
        self.btn_earlier = QPushButton("Move earlier")
        self.btn_earlier.clicked.connect(lambda: self._move_current(-1))
        header.addWidget(self.btn_earlier)
        self.btn_later = QPushButton("Move later")
        self.btn_later.clicked.connect(lambda: self._move_current(1))
        header.addWidget(self.btn_later)
        self.btn_box = QPushButton("Edit box")
        self.btn_box.clicked.connect(self._edit_box)
        header.addWidget(self.btn_box)
        self.btn_merge = QPushButton("Merge next")
        self.btn_merge.clicked.connect(self._merge_next)
        header.addWidget(self.btn_merge)
        self.btn_split = QPushButton("Split panel")
        self.btn_split.clicked.connect(self._split_current)
        header.addWidget(self.btn_split)
        self.btn_draw = QPushButton("Draw panel")
        self.btn_draw.setCheckable(True)
        self.btn_draw.clicked.connect(self._toggle_draw)
        header.addWidget(self.btn_draw)
        self.btn_delete = QPushButton("Delete panel")
        self.btn_delete.clicked.connect(self._delete_current)
        header.addWidget(self.btn_delete)
        self.btn_grow = QPushButton("+")
        self.btn_grow.setFixedWidth(30)
        self.btn_grow.setToolTip("Grow panel by 20 px")
        self.btn_grow.clicked.connect(lambda: self._resize_panel(20))
        header.addWidget(self.btn_grow)
        self.btn_shrink = QPushButton("−")
        self.btn_shrink.setFixedWidth(30)
        self.btn_shrink.setToolTip("Shrink panel by 20 px")
        self.btn_shrink.clicked.connect(lambda: self._resize_panel(-20))
        header.addWidget(self.btn_shrink)
        self.btn_export_masks = QPushButton("Export masks")
        self.btn_export_masks.clicked.connect(self._export_masks)
        header.addWidget(self.btn_export_masks)
        self.btn_save = QPushButton("Save")
        self.btn_save.setToolTip("Save panel changes to the project")
        self.btn_save.clicked.connect(self.accept)
        header.addWidget(self.btn_save)
        self.btn_fit = QPushButton("Fit")
        self.btn_fit.clicked.connect(self._fit)
        header.addWidget(self.btn_fit)
        root.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(6)
        label = QLabel("Detected segments")
        label.setObjectName("sectionTitle")
        ll.addWidget(label)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._list_changed)
        ll.addWidget(self.list, 1)
        splitter.addWidget(left)

        center = QFrame()
        center.setObjectName("panelCard")
        cl = QVBoxLayout(center)
        cl.setContentsMargins(8, 8, 8, 8)
        cl.setSpacing(8)
        self.view = ZoomView()
        self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.view.setDragMode(QGraphicsView.ScrollHandDrag)
        self.view.setScene(QGraphicsScene(self))
        self.view.setMinimumWidth(560)
        self.view.stepRequested.connect(self._step)
        self.view.drawRequested.connect(self._draw_panel)
        cl.addWidget(self.view, 1)
        scroll_row = QHBoxLayout()
        self.scroll = QSlider(Qt.Horizontal)
        self.scroll.setRange(0, 0)
        self.scroll.valueChanged.connect(self._scroll_changed)
        scroll_row.addWidget(self.scroll, 1)
        self.position = QLabel("0 / 0")
        self.position.setObjectName("fieldHint")
        scroll_row.addWidget(self.position)
        self.btn_scroll_left = QPushButton("◀")
        self.btn_scroll_left.setFixedWidth(38)
        self.btn_scroll_left.setToolTip("Scroll image left")
        self.btn_scroll_left.clicked.connect(
            lambda: self._scroll_view(-120, horizontal=True))
        scroll_row.addWidget(self.btn_scroll_left)
        self.btn_scroll_right = QPushButton("▶")
        self.btn_scroll_right.setFixedWidth(38)
        self.btn_scroll_right.setToolTip("Scroll image right")
        self.btn_scroll_right.clicked.connect(
            lambda: self._scroll_view(120, horizontal=True))
        scroll_row.addWidget(self.btn_scroll_right)
        self.btn_scroll_up = QPushButton("↑")
        self.btn_scroll_up.setFixedWidth(30)
        self.btn_scroll_up.setToolTip("Scroll image up")
        self.btn_scroll_up.clicked.connect(lambda: self._scroll_view(-120))
        scroll_row.addWidget(self.btn_scroll_up)
        self.btn_scroll_down = QPushButton("↓")
        self.btn_scroll_down.setFixedWidth(30)
        self.btn_scroll_down.setToolTip("Scroll image down")
        self.btn_scroll_down.clicked.connect(lambda: self._scroll_view(120))
        scroll_row.addWidget(self.btn_scroll_down)
        cl.addLayout(scroll_row)
        self.zoom_hint = QLabel(
            "Wheel scrolls a zoomed image and never changes panels · Ctrl+wheel zoom · ←/→/↑/↓ scroll · Next/Previous changes panels")
        self.zoom_hint.setObjectName("fieldHint")
        cl.addWidget(self.zoom_hint)
        splitter.addWidget(center)

        right = QFrame()
        right.setObjectName("panelCard")
        right.setMinimumWidth(300)
        right.setMaximumWidth(380)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)
        self.title = QLabel("No segment")
        self.title.setObjectName("projName")
        self.title.setWordWrap(True)
        rl.addWidget(self.title)
        self.meta = QLabel("")
        self.meta.setObjectName("muted")
        self.meta.setWordWrap(True)
        rl.addWidget(self.meta)
        rl.addWidget(QLabel("Visual analysis"))
        self.analysis = QTextEdit()
        self.analysis.setReadOnly(True)
        self.analysis.setMinimumHeight(130)
        rl.addWidget(self.analysis)
        rl.addWidget(QLabel("Narration"))
        self.narration = QTextEdit()
        self.narration.setReadOnly(True)
        self.narration.setMinimumHeight(100)
        rl.addWidget(self.narration)
        rl.addStretch()
        self.btn_trim = QPushButton("Trim bubbles")
        self.btn_trim.setToolTip("Shrink the panel to move detected bubbles outside the crop")
        self.btn_trim.clicked.connect(self._trim_bubbles)
        rl.addWidget(self.btn_trim)
        self.btn_trim_margins = QPushButton("Trim white margins")
        self.btn_trim_margins.setToolTip("Remove outer white space from the panel crop")
        self.btn_trim_margins.clicked.connect(self._trim_margins)
        rl.addWidget(self.btn_trim_margins)
        self.btn_source = QPushButton("Open source")
        self.btn_source.clicked.connect(self._open_source)
        rl.addWidget(self.btn_source)
        splitter.addWidget(right)
        splitter.setSizes([300, 760, 320])
        root.addWidget(splitter, 1)

    def _apply_theme(self):
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        self.setStyleSheet(f"""
            QDialog {{ background: {t['background']}; color: {t['text']}; }}
            QLabel {{ color: {t['text']}; background: transparent; }}
            QLabel#sectionTitle, QLabel#projName {{ color: {t['text']}; }}
            QLabel#muted, QLabel#fieldHint, QLabel#pageSubtitle {{ color: {t['muted']}; }}
            QListWidget, QTextEdit {{
                background: {t['card']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 6px;
            }}
            QListWidget::item {{ padding: 6px; }}
            QListWidget::item:selected {{ background: {t['card_hover']}; color: {t['accent']}; }}
            QFrame#panelCard {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 8px; }}
            QPushButton {{
                background: {t['card']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 6px; padding: 6px 12px;
            }}
            QPushButton:hover {{ border-color: {t['accent']}; }}
            QPushButton:disabled {{ color: {t['muted']}; }}
        """)

    def _populate_list(self):
        self.list.blockSignals(True)
        self.list.clear()
        self.entries = []
        for source, segments in self.groups.items():
            name = os.path.basename(source) if source else "Source"
            unit = "shot" if segments[0].visual.type == "clip" else "panel"
            header = QListWidgetItem(f"{name} · {len(segments)} {unit}(s)")
            header.setFlags(Qt.NoItemFlags)
            font = header.font()
            font.setBold(True)
            header.setFont(font)
            self.list.addItem(header)
            for number, segment in enumerate(segments, start=1):
                is_video = segment.visual.type == "clip"
                prefix = f"Shot {number}" if is_video else f"Panel {number}"
                if is_video:
                    text = (f"{prefix}  ·  {segment.visual.start:.1f}–"
                            f"{segment.visual.end:.1f}s  ·  {name}")
                else:
                    page = os.path.basename(segment.source_path or segment.visual.file or "")
                    text = f"{prefix}/{len(segments)}  ·  {page}  ·  {name}"
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, segment)
                item.setToolTip(segment.analysis or text)
                self.list.addItem(item)
                self.entries.append((segment, number, len(segments)))
        self.list.blockSignals(False)

    def _select_index(self, index, fit_view=True):
        if not self.entries:
            return
        index = max(0, min(index, len(self.entries) - 1))
        self.current_index = index
        self.scroll.blockSignals(True)
        self.scroll.setRange(0, len(self.entries) - 1)
        self.scroll.setValue(index)
        self.scroll.blockSignals(False)
        self.position.setText(f"{index + 1} / {len(self.entries)}")
        center = None
        if not fit_view and self.view.scene() is not None:
            center = self.view.mapToScene(self.view.viewport().rect().center())
        # Rows include source headers; find the item holding this segment.
        self.list.blockSignals(True)
        for item_index in range(self.list.count()):
            item = self.list.item(item_index)
            if item.data(Qt.UserRole) is self.entries[index][0]:
                self.list.setCurrentItem(item)
                break
        self.list.blockSignals(False)
        self._show(self.entries[index], fit_view=fit_view)
        if center is not None:
            self.view.centerOn(center)

    def _list_changed(self, current, previous):
        if current is None:
            return
        segment = current.data(Qt.UserRole)
        if segment is None:
            return
        for index, entry in enumerate(self.entries):
            if entry[0] is segment:
                self.current_index = index
                self._show(entry)
                return

    def _step(self, delta):
        if self.entries:
            self._select_index(self.current_index + delta)

    def _scroll_changed(self, value):
        if self.entries and value != self.current_index:
            self._select_index(value)

    def _move_current(self, delta):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        group = self.groups.get(self._source_group(segment), [])
        if segment not in group:
            return
        position = group.index(segment)
        target = position + delta
        if target < 0 or target >= len(group):
            return
        source_index = self.project.segments.index(segment)
        other = group[target]
        target_index = self.project.segments.index(other)
        self.project.segments.pop(source_index)
        self.project.segments.insert(target_index, segment)
        self.changed = True
        self.groups = {}
        self._build_groups()
        self._populate_list()
        self._select_index(self.project.segments.index(segment))

    def _edit_box(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        if not segment.panel_bbox or not segment.source_path:
            return
        source = segment.source_path
        image = QImage(source)
        if image.isNull():
            return
        dialog = BoxEditDialog(
            segment.panel_bbox, image.width(), image.height(), self)
        if dialog.exec() != dialog.Accepted:
            return
        bbox = dialog.value()
        segment.panel_bbox = bbox
        self._crop_to_bbox(segment)
        self.changed = True
        self._show(self.entries[self.current_index])
        self.position.setText("Panel corrected · save project to keep")

    def _merge_next(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        group = self.groups.get(self._source_group(segment), [])
        if segment not in group:
            return
        position = group.index(segment)
        if position >= len(group) - 1:
            return
        following = group[position + 1]
        if (following.source_path or following.visual.file) != (
                segment.source_path or segment.visual.file):
            return
        if not segment.panel_bbox or not following.panel_bbox:
            return
        b1, b2 = segment.panel_bbox, following.panel_bbox
        x1, y1 = min(b1[0], b2[0]), min(b1[1], b2[1])
        x2 = max(b1[0] + b1[2], b2[0] + b2[2])
        y2 = max(b1[1] + b1[3], b2[1] + b2[3])
        segment.panel_bbox = [x1, y1, x2 - x1, y2 - y1]
        segment.narration = " ".join(
            text for text in (segment.narration, following.narration) if text)
        segment.analysis = " ".join(
            text for text in (segment.analysis, following.analysis) if text)
        segment.user_edited = True
        self._crop_to_bbox(segment)
        self.project.segments.remove(following)
        self.changed = True
        self.groups = {}
        self._build_groups()
        self._populate_list()
        self._select_index(self.project.segments.index(segment))

    def _split_current(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        bbox, source = segment.panel_bbox, segment.source_path
        if not bbox or not source:
            return
        x, y, w, h = bbox
        if h < 40:
            return
        top_h = h // 2
        frame = cv2.imread(source)
        if frame is None:
            return
        segment.panel_bbox = [x, y, w, top_h]
        self._crop_to_bbox(segment)
        new_id = max((item.id for item in self.project.segments), default=0) + 1
        if segment.visual.file:
            target = Path(segment.visual.file).with_name(
                Path(segment.visual.file).stem + f"_split_{new_id}.jpg")
        else:
            target = Path("samples/panels") / f"split_{new_id}.jpg"
        bottom = frame[y + top_h:y + h, x:x + w]
        if bottom.size:
            target.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(target), bottom)
        new_segment = Segment(
            id=new_id,
            visual=Visual(type="image", file=str(target)),
            analysis="Split from segment " + str(segment.id),
            narration="",
            word_budget=segment.word_budget,
            source_label=segment.source_label,
            source_path=source,
            panel_bbox=[x, y + top_h, w, h - top_h],
            panel_confidence=segment.panel_confidence,
            user_edited=True,
        )
        self.project.segments.insert(
            self.project.segments.index(segment) + 1, new_segment)
        self.changed = True
        self.groups = {}
        self._build_groups()
        self._populate_list()
        self._select_index(self.project.segments.index(segment))

    def _toggle_draw(self):
        enabled = self.btn_draw.isChecked()
        self.view.set_draw_mode(enabled)
        self.position.setText(
            "Drag on the page to add a panel" if enabled else "Draw mode off")

    def _first_image_source(self):
        for path in self.project.source_files:
            if os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"):
                return path
        for segment in self.project.segments:
            if segment.visual.type == "image" and segment.source_path:
                return segment.source_path
        return None

    def _show_empty_source(self):
        source = self._first_image_source()
        if not source or not os.path.exists(source):
            self.view.scene().clear()
            self.title.setText("No source image")
            self.meta.setText("Import an image first.")
            return
        pixmap = QPixmap(source)
        if pixmap.isNull():
            return
        scene = self.view.scene()
        scene.clear()
        scene.addItem(QGraphicsPixmapItem(pixmap))
        scene.setSceneRect(QRectF(pixmap.rect()))
        self._fit_page(pixmap)
        self.title.setText("No panels yet")
        self.meta.setText("Click Draw panel and drag on the page to add the first panel.")
        self.position.setText("0 / 0")
        self.btn_draw.setEnabled(True)

    def _draw_panel(self, rect):
        current = self.entries[self.current_index][0] if self.entries else None
        source = current.source_path if current is not None else self._first_image_source()
        if not source or not os.path.exists(source):
            return
        frame = cv2.imread(source)
        if frame is None:
            return
        height, width = frame.shape[:2]
        x = max(0, min(int(rect.x()), width - 20))
        y = max(0, min(int(rect.y()), height - 20))
        w = max(20, min(int(rect.width()), width - x))
        h = max(20, min(int(rect.height()), height - y))
        new_id = max((item.id for item in self.project.segments), default=0) + 1
        if current is not None and current.visual.file:
            target = Path(current.visual.file).with_name(
                Path(current.visual.file).stem + f"_draw_{new_id}.jpg")
        else:
            target = Path("samples/panels") / f"review_draw_{new_id}.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(target), frame[y:y + h, x:x + w])
        new_segment = Segment(
            id=new_id,
            visual=Visual(type="image", file=str(target)),
            analysis="Manually added panel",
            narration="",
            word_budget=current.word_budget if current is not None else 12,
            source_label=(current.source_label if current is not None
                          else os.path.basename(source)),
            source_path=source,
            panel_bbox=[x, y, w, h],
            panel_confidence=1.0,
            user_edited=True,
        )
        if current is not None:
            index = self.project.segments.index(current) + 1
        else:
            index = len(self.project.segments)
        self.project.segments.insert(index, new_segment)
        self.changed = True
        self.groups = {}
        self._build_groups()
        self._populate_list()
        self._select_index(self.project.segments.index(new_segment), fit_view=False)
        self.btn_draw.setChecked(True)
        self.view.set_draw_mode(True)
        self.position.setText("Panel added. Drag again for another panel, or turn Draw panel off.")

    def _trim_margins(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        source = segment.source_path
        bbox = segment.panel_bbox
        if not source or not bbox:
            return
        frame = cv2.imread(source)
        if frame is None:
            return
        x, y, w, h = [int(value) for value in bbox]
        crop = frame[y:y + h, x:x + w]
        if crop.size == 0:
            return
        left, top, crop_w, crop_h = trim_white_bbox(crop)
        if (crop_w, crop_h) == (w, h):
            self.position.setText("No outer white margin found")
            return
        segment.panel_bbox = [x + left, y + top, crop_w, crop_h]
        segment.user_edited = True
        if segment.visual.file and os.path.abspath(segment.visual.file) == os.path.abspath(source):
            segment.visual.file = str(
                Path(source).with_name(Path(source).stem + "_trim_margin.jpg"))
        self._crop_to_bbox(segment)
        self.changed = True
        self._select_index(self.project.segments.index(segment), fit_view=False)
        self.position.setText(
            f"Margins trimmed · panel {crop_w}×{crop_h} · save to keep")

    def _trim_bubbles(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        source = segment.source_path
        bbox = segment.panel_bbox
        if not source or not bbox:
            return
        frame = cv2.imread(source)
        if frame is None:
            return
        x, y, w, h = [int(value) for value in bbox]
        crop = frame[y:y + h, x:x + w]
        if crop.size == 0:
            return
        bubbles = [
            (bx + x, by + y, bw, bh)
            for bx, by, bw, bh in bubble_boxes(crop)
        ]
        if not bubbles:
            self.position.setText("No speech bubbles found in this panel")
            return
        new_bbox = trim_panel_bbox((x, y, w, h), bubbles)
        if new_bbox == (x, y, w, h):
            self.position.setText("Bubble covers the panel; no safe trim")
            return
        segment.panel_bbox = list(new_bbox)
        segment.user_edited = True
        if segment.visual.file and os.path.abspath(segment.visual.file) == os.path.abspath(source):
            segment.visual.file = str(
                Path(source).with_name(Path(source).stem + "_trim.jpg"))
        self._crop_to_bbox(segment)
        self.changed = True
        self._select_index(self.project.segments.index(segment), fit_view=False)
        self.position.setText(
            f"Panel trimmed to {new_bbox[2]}×{new_bbox[3]} · save to keep")

    def _scroll_view(self, delta, horizontal=False):
        bar = (self.view.horizontalScrollBar() if horizontal
               else self.view.verticalScrollBar())
        bar.setValue(bar.value() + delta)

    def _resize_panel(self, delta):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        if not segment.panel_bbox or not segment.source_path:
            return
        frame = cv2.imread(segment.source_path)
        if frame is None:
            return
        height, width = frame.shape[:2]
        x, y, w, h = [int(value) for value in segment.panel_bbox]
        x -= delta // 2
        y -= delta // 2
        w += delta
        h += delta
        w, h = max(20, w), max(20, h)
        x = max(0, min(x, width - w))
        y = max(0, min(y, height - h))
        segment.panel_bbox = [x, y, w, h]
        segment.user_edited = True
        self._crop_to_bbox(segment)
        self.changed = True
        self._select_index(self.project.segments.index(segment))

    def _delete_current(self):
        if not self.entries:
            return
        segment = self.entries[self.current_index][0]
        index = self.project.segments.index(segment)
        self.project.segments.remove(segment)
        self.changed = True
        self.groups = {}
        self._build_groups()
        self._populate_list()
        if self.entries:
            self._select_index(min(index, len(self.entries) - 1))
        else:
            self._show_empty_source()

    def _export_masks(self):
        output = QFileDialog.getExistingDirectory(
            self, "Export corrected panel masks")
        if not output:
            return
        root = Path(output)
        image_out = root / "images"
        mask_out = root / "masks"
        panel_out = root / "panels"
        image_out.mkdir(parents=True, exist_ok=True)
        mask_out.mkdir(parents=True, exist_ok=True)
        panel_out.mkdir(parents=True, exist_ok=True)
        pages = {}
        for segment in self.project.segments:
            if segment.visual.type != "image" or not segment.source_path:
                continue
            if not segment.panel_bbox:
                continue
            pages.setdefault(segment.source_path, []).append(segment)
        rows = []
        annotations = []
        panel_count = 0
        for source, segments in pages.items():
            frame = cv2.imread(source)
            if frame is None:
                continue
            height, width = frame.shape[:2]
            name = hashlib.md5(source.encode("utf-8")).hexdigest()[:12]
            mask = np.zeros((height, width), dtype=np.uint8)
            panels = []
            for index, segment in enumerate(segments, start=1):
                x, y, w, h = [int(value) for value in segment.panel_bbox]
                x = max(0, min(x, width - 1))
                y = max(0, min(y, height - 1))
                w = max(1, min(w, width - x))
                h = max(1, min(h, height - y))
                mask[y:y + h, x:x + w] = 255
                crop_name = f"{name}_p{index:02d}.jpg"
                crop_path = panel_out / crop_name
                cv2.imwrite(str(crop_path), frame[y:y + h, x:x + w])
                panels.append({
                    "bbox": [x, y, w, h],
                    "crop": f"panels/{crop_name}",
                    "source_label": segment.source_label,
                })
                panel_count += 1
            image_path = image_out / f"{name}.jpg"
            mask_path = mask_out / f"{name}.png"
            cv2.imwrite(str(image_path), frame)
            cv2.imwrite(str(mask_path), mask)
            rows.append((str(image_path), str(mask_path)))
            annotations.append({
                "image": f"images/{name}.jpg",
                "mask": f"masks/{name}.png",
                "source": source,
                "source_label": segments[0].source_label if segments else "",
                "width": width,
                "height": height,
                "panels": panels,
            })
        (root / "train.txt").write_text(
            "\n".join(f"{image}\t{mask}" for image, mask in rows) + "\n",
            encoding="utf-8")
        (root / "annotations.json").write_text(
            json.dumps({"pages": annotations}, indent=2), encoding="utf-8")
        (root / "dataset.json").write_text(json.dumps({
            "images": "images/",
            "masks": "masks/",
            "panels": "panels/",
            "annotations": "annotations.json",
            "class_names": ["background", "panel"],
            "num_classes": 2,
            "count": len(rows),
            "panel_count": panel_count,
            "license": "User-corrected project annotations",
        }, indent=2), encoding="utf-8")
        self.position.setText(
            f"Exported {len(rows)} page(s), {panel_count} panel crop(s), masks and annotations")

    def _crop_to_bbox(self, segment):
        source = segment.source_path
        if not source or not segment.panel_bbox or not segment.visual.file:
            return
        import cv2
        frame = cv2.imread(source)
        if frame is None:
            return
        x, y, w, h = [int(value) for value in segment.panel_bbox]
        crop = frame[y:y + h, x:x + w]
        if crop.size and os.path.abspath(segment.visual.file) != os.path.abspath(source):
            cv2.imwrite(segment.visual.file, crop)

    def _box_changed(self, segment, bbox):
        self.changed = True
        self._crop_to_bbox(segment)
        self.position.setText("Box updated · release to apply · save project to keep")


    def _fit_page(self, pixmap, bbox=None):
        if pixmap is None or pixmap.isNull():
            return
        viewport = self.view.viewport().size()
        if viewport.width() < 20 or viewport.height() < 20:
            return
        scale = min(viewport.width() / pixmap.width(),
                    viewport.height() / pixmap.height())
        # A 14k-pixel strip fitted by height becomes a 67-pixel-wide sliver.
        # For tall strips, fit the width and scroll vertically instead.
        if pixmap.height() > pixmap.width() * 3 and scale * pixmap.width() < 280:
            self.view.resetTransform()
            width_scale = max(0.01, (viewport.width() - 40) / pixmap.width())
            self.view.scale(width_scale, width_scale)
            if bbox and len(bbox) == 4:
                x, y, w, h = bbox
                self.view.centerOn(x + w / 2, y + h / 2)
            else:
                self.view.centerOn(pixmap.width() / 2, viewport.height() / (2 * width_scale))
        else:
            self.view.fitInView(
                QRectF(pixmap.rect()), Qt.KeepAspectRatio)

    def _fit(self):
        segment = self.entries[self.current_index][0] if self.entries else None
        if not segment:
            return
        pixmap, _ = self._frame_for(segment)
        self._fit_page(pixmap, segment.panel_bbox)

    def _frame_for(self, segment):
        source = segment.source_path or segment.visual.file
        if not source or not os.path.exists(source):
            return None, "Missing source"
        ext = os.path.splitext(source)[1].lower()
        if ext in (".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"):
            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                return None, "Cannot open video"
            midpoint = max(0.0, (segment.visual.start + segment.visual.end) / 2)
            cap.set(cv2.CAP_PROP_POS_MSEC, midpoint * 1000)
            ok, frame = cap.read()
            cap.release()
            if not ok:
                return None, "Cannot decode video frame"
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, _ = frame.shape
            image = QImage(frame.data, w, h, 3 * w, QImage.Format_RGB888).copy()
            return QPixmap.fromImage(image), f"Video frame at {midpoint:.1f}s"
        pixmap = QPixmap(source)
        if pixmap.isNull():
            return None, "Cannot load image"
        return pixmap, "Source page"

    def _show(self, entry, fit_view=True):
        segment, number, total = entry
        pixmap, _ = self._frame_for(segment)
        scene = self.view.scene()
        scene.clear()
        if pixmap is None:
            placeholder = QPixmap(900, 600)
            placeholder.fill(QColor(PAINT["card"]))
            pixmap = placeholder
        item = QGraphicsPixmapItem(pixmap)
        scene.addItem(item)
        scene.setSceneRect(QRectF(pixmap.rect()))
        accent = PAINT["accent"]
        if segment.visual.type == "image":
            page_source = self._normalized_source(segment)
            siblings = [
                sibling for sibling in self.project.segments
                if self._normalized_source(sibling) == page_source
            ]
            for sibling_number, sibling in enumerate(siblings, start=1):
                if not sibling.panel_bbox or len(sibling.panel_bbox) != 4:
                    continue
                x, y, w, h = sibling.panel_bbox
                current = sibling is segment
                editable = EditablePanelBox(
                    QRectF(x, y, w, h),
                    QRectF(0, 0, pixmap.width(), pixmap.height()),
                    sibling, accent, self._box_changed)
                editable.setSelected(current)
                scene.addItem(editable)
                text = QGraphicsSimpleTextItem(f"P{sibling_number}")
                text.setBrush(QColor(PAINT["paper"]))
                text.setFont(QFont("Arial", 18, QFont.Bold))
                text.setParentItem(editable)
                text.setPos(8, 6)
                text.setZValue(3)
                text.setAcceptedMouseButtons(Qt.NoButton)
        else:
            label = QGraphicsSimpleTextItem(
                f"SHOT {number}/{total}   {segment.visual.start:.1f}–{segment.visual.end:.1f}s")
            label.setBrush(QColor(PAINT["paper"]))
            label.setFont(QFont("Arial", 22, QFont.Bold))
            label.setPos(20, 20)
            scene.addItem(label)
        if fit_view:
            self._fit_page(pixmap, segment.panel_bbox)
            QTimer.singleShot(0, lambda: self._fit_page(pixmap, segment.panel_bbox))
        self.title.setText(f"Segment {segment.id} · {segment.source_label or ''}")
        if segment.visual.type == "image":
            bbox = segment.panel_bbox or []
            detail = f"Panel {number}/{total}"
            if len(bbox) == 4:
                detail += f"  ·  x={bbox[0]}, y={bbox[1]}, {bbox[2]}×{bbox[3]}"
            if segment.panel_confidence is not None:
                detail += f"  ·  confidence {segment.panel_confidence:.0%}"
        else:
            detail = (f"Shot {number}/{total}  ·  {segment.visual.start:.2f}–"
                      f"{segment.visual.end:.2f}s")
        if segment.analysis_confidence is not None:
            detail += f"  ·  analysis {segment.analysis_confidence:.0%}"
        self.meta.setText(detail)
        self.analysis.setPlainText(segment.analysis or "Not analyzed yet.")
        self.narration.setPlainText(segment.narration or "No narration yet.")
        self.btn_prev.setEnabled(self.current_index > 0)
        self.btn_next.setEnabled(self.current_index < len(self.entries) - 1)
        group = self.groups.get(self._source_group(segment), [])
        position = group.index(segment) if segment in group else 0
        self.btn_earlier.setEnabled(position > 0)
        self.btn_later.setEnabled(position < len(group) - 1)
        self.btn_box.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path))
        self.btn_split.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path) and segment.panel_bbox[3] >= 40)
        self.btn_merge.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and position < len(group) - 1)
        self.btn_grow.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path))
        self.btn_shrink.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path))
        self.btn_draw.setEnabled(
            segment.visual.type == "image" and bool(segment.source_path))
        self.btn_trim.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path))
        self.btn_trim_margins.setEnabled(
            segment.visual.type == "image" and bool(segment.panel_bbox)
            and bool(segment.source_path))
        self.btn_delete.setEnabled(True)
        self.btn_export_masks.setEnabled(bool(self.project.segments))

    def _open_source(self):
        segment = self.entries[self.current_index][0] if self.entries else None
        if not segment:
            return
        source = segment.source_path or segment.visual.file
        if source and os.path.exists(source):
            QDesktopServices.openUrl(QUrl.fromLocalFile(source))
