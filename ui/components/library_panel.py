"""Shared library workspace panel (M1): category rail + search + cards.

One grammar for Transitions / Titles / Captions / Effects / Audio,
following the library-grid pattern: left category rail, search box,
sort, thumbnail card grid, drag-to-timeline plus double-click / Apply.
Thumbnails are drawn natively with QPainter (no external assets) and
cached. All colors come from design tokens; no raw hex here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QMimeData, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor, QDrag, QFont, QFontMetrics, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF,
)
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QStyle,
    QStyledItemDelegate, QVBoxLayout, QWidget,
)

from core.editor.library_presets import (
    LIBRARY_MIME, LibraryPreset, categories_for, filter_presets,
)
from ui.theme.tokens import PAINT, get_tokens

_THUMB_W, _THUMB_H = 240, 135
_CARD_W, _CARD_H = 118, 108
_thumb_cache: Dict[str, QPixmap] = {}


def _c(name: str, alpha: int = 255) -> QColor:
    color = QColor(PAINT[name])
    color.setAlpha(alpha)
    return color


def _scene(painter: QPainter, rect: QRectF, variant: str = "a") -> None:
    """Flat two-panel sample scene (violet A / teal B), drawn natively."""
    if variant == "bw":
        sky, hill, sun = "faint", "muted", "text"
    elif variant == "b":
        sky, hill, sun = "teal", "clip_audio", "caption_hi"
    else:
        sky, hill, sun = "accent", "clip_video", "amber"
    painter.fillRect(rect, _c(sky))
    painter.setPen(Qt.NoPen)
    painter.setBrush(_c(sun))
    painter.drawEllipse(QRectF(rect.right() - 52, rect.top() + 14, 30, 30))
    painter.setBrush(_c(hill))
    base = rect.bottom()
    painter.drawPolygon(QPolygonF([
        QPointF(rect.left(), base),
        QPointF(rect.left() + rect.width() * 0.38, rect.top() + 46),
        QPointF(rect.left() + rect.width() * 0.62, base)]))
    painter.setBrush(_c("ink", 120))
    painter.drawPolygon(QPolygonF([
        QPointF(rect.left() + rect.width() * 0.45, base),
        QPointF(rect.left() + rect.width() * 0.78, rect.top() + 62),
        QPointF(rect.right(), base)]))


def _draw_transition(painter: QPainter, rect: QRectF, style: str) -> None:
    _scene(painter, rect, "a")
    w, h = rect.width(), rect.height()
    if style == "cut":
        painter.save()
        painter.setClipRect(QRectF(rect.left() + w / 2, rect.top(),
                                   w / 2, h))
        _scene(painter, rect, "b")
        painter.restore()
        painter.setPen(QPen(_c("paper"), 2))
        painter.drawLine(QPointF(rect.left() + w / 2, rect.top()),
                         QPointF(rect.left() + w / 2, rect.bottom()))
    elif style in ("dissolve",):
        painter.save()
        painter.setOpacity(0.55)
        _scene(painter, rect, "b")
        painter.restore()
    elif style in ("fadeblack", "dipblack"):
        painter.fillRect(rect, _c("ink", 205 if style == "dipblack" else 165))
        painter.save()
        painter.setOpacity(0.35)
        _scene(painter, rect, "b")
        painter.restore()
    elif style == "flash":
        painter.fillRect(rect, _c("paper", 215))
        painter.save()
        painter.setOpacity(0.3)
        _scene(painter, rect, "b")
        painter.restore()
    elif style.startswith("slide") or style == "whip":
        offset = {"slideleft": (w * 0.45, 0), "slideright": (-w * 0.45, 0),
                  "slideup": (0, h * 0.45), "slidedown": (0, -h * 0.45),
                  "whip": (w * 0.6, 0)}[style]
        painter.save()
        painter.setClipRect(rect)
        _scene(painter, rect.translated(*offset), "b")
        painter.restore()
        if style == "whip":
            painter.setPen(QPen(_c("paper", 170), 2))
            for i in range(3):
                y = rect.top() + 34 + i * 30
                painter.drawLine(QPointF(rect.left() + 18, y),
                                 QPointF(rect.left() + 84, y))
    elif style.startswith("wipe"):
        frac = 0.55
        clip = {
            "wipeleft": QRectF(rect.left(), rect.top(), w * frac, h),
            "wiperight": QRectF(rect.right() - w * frac, rect.top(),
                                w * frac, h),
            "wipeup": QRectF(rect.left(), rect.top(), w, h * frac),
            "wipedown": QRectF(rect.left(), rect.bottom() - h * frac,
                               w, h * frac),
        }[style]
        painter.save()
        painter.setClipRect(clip)
        _scene(painter, rect, "b")
        painter.restore()
        painter.setPen(QPen(_c("paper"), 2))
        painter.drawRect(clip)
    elif style == "circleopen":
        painter.save()
        path = QPainterPath()
        path.addEllipse(QRectF(rect.center().x() - 52,
                               rect.center().y() - 52, 104, 104))
        painter.setClipPath(path)
        _scene(painter, rect, "b")
        painter.restore()
        painter.setPen(QPen(_c("paper"), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QRectF(rect.center().x() - 52,
                                   rect.center().y() - 52, 104, 104))
    elif style == "zoomin":
        painter.save()
        painter.setClipRect(rect)
        big = QRectF(rect.left() - w * 0.22, rect.top() - h * 0.22,
                     w * 1.44, h * 1.44)
        _scene(painter, big, "b")
        painter.restore()
    else:
        _scene(painter, rect, "b")


def _sample_text(painter: QPainter, rect: QRectF, text: str,
                 color_key: str, size: int, position: str,
                 bold: bool = True, boxed: bool = False,
                 highlight_words: int = 0) -> None:
    font = QFont()
    font.setPixelSize(size)
    font.setBold(bold)
    painter.setFont(font)
    metrics = QFontMetrics(font)
    while size > 12 and metrics.horizontalAdvance(
            max(text.split("\n"), key=len)) > rect.width() - 18:
        size -= 2
        font.setPixelSize(size)
        painter.setFont(font)
        metrics = QFontMetrics(font)
    if "\n" in text:
        lines = text.split("\n")
        line_h = size + 5
        total_h = line_h * len(lines)
        if position == "top":
            start_y = rect.top() + 12 + size
        elif position == "center":
            start_y = rect.center().y() - total_h / 2 + size
        else:
            start_y = rect.bottom() - 14 - total_h + size
        for i, line in enumerate(lines):
            _sample_text(painter,
                         QRectF(rect.left(), start_y + i * line_h - size,
                                rect.width(), line_h),
                         line, color_key, size,
                         "lower-left" if position == "lower-left"
                         else "center", bold, boxed, highlight_words)
        return
    shown = metrics.elidedText(text, Qt.ElideRight, int(rect.width() - 20))
    text_w = metrics.horizontalAdvance(shown)
    if position == "lower-left":
        x, y = rect.left() + 12, rect.bottom() - 16
        align = Qt.AlignLeft
    elif position == "top":
        x, y = rect.center().x() - text_w / 2, rect.top() + size + 10
        align = Qt.AlignCenter
    elif position == "center":
        x, y = rect.center().x() - text_w / 2, rect.center().y() + size / 3
        align = Qt.AlignCenter
    else:
        x, y = rect.center().x() - text_w / 2, rect.bottom() - 16
        align = Qt.AlignCenter
    if boxed:
        painter.setPen(Qt.NoPen)
        painter.setBrush(_c("ink", 225))
        painter.drawRoundedRect(
            QRectF(x - 8, y - size - 4, text_w + 16, size + 14), 4, 4)
    # Outline pass, then fill (karaoke: first words in highlight color).
    words = shown.split(" ")
    cursor = x
    for index, word in enumerate(words):
        piece = word + (" " if index < len(words) - 1 else "")
        painter.setPen(QPen(_c("ink"), 3))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            painter.drawText(QPointF(cursor + dx, y + dy), piece)
        painter.setPen(_c("caption_hi" if index < highlight_words
                          else color_key))
        painter.drawText(QPointF(cursor, y), piece)
        cursor += metrics.horizontalAdvance(piece)
    _ = align


def _draw_effect(painter: QPainter, rect: QRectF, preset_id: str) -> None:
    if preset_id == "effect:bw":
        _scene(painter, rect, "bw")
    elif preset_id == "effect:blurred-bg":
        painter.save()
        painter.setOpacity(0.55)
        _scene(painter, rect, "b")
        painter.restore()
        painter.fillRect(rect, _c("ink", 70))
        inner = rect.adjusted(34, 12, -34, -12)
        _scene(painter, inner, "a")
        painter.setPen(QPen(_c("paper", 200), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(inner)
    elif preset_id == "effect:shake":
        painter.save()
        painter.setOpacity(0.45)
        _scene(painter, rect.translated(-9, 5), "a")
        painter.restore()
        painter.save()
        painter.setClipRect(rect)
        _scene(painter, rect.translated(7, -4), "a")
        painter.restore()
    elif preset_id == "effect:zoom-punch":
        painter.save()
        painter.setClipRect(rect)
        _scene(painter, QRectF(rect.left() - 42, rect.top() - 24,
                               rect.width() + 84, rect.height() + 48), "a")
        painter.restore()
        painter.setPen(QPen(_c("paper", 180), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(rect.adjusted(26, 15, -26, -15))
    else:
        _scene(painter, rect, "a")
        if preset_id == "effect:color-pop":
            painter.fillRect(rect, _c("accent", 55))
            painter.fillRect(QRectF(rect.left(), rect.bottom() - 26,
                                    rect.width(), 26), _c("teal", 90))
        elif preset_id == "effect:warm":
            painter.fillRect(rect, _c("amber", 85))
        elif preset_id == "effect:cool":
            painter.fillRect(rect, _c("cyan", 80))
        elif preset_id == "effect:vignette":
            for inset, alpha in ((0, 150), (14, 95), (28, 50)):
                painter.setPen(QPen(_c("ink", alpha), 14))
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(rect.adjusted(inset, inset,
                                               -inset, -inset))


def _draw_audio(painter: QPainter, rect: QRectF,
                preset: LibraryPreset) -> None:
    painter.fillRect(rect, _c("card"))
    if not preset.params.get("path"):
        painter.setPen(QPen(_c("faint"), 2, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(rect.adjusted(16, 14, -16, -14), 8, 8)
        painter.setPen(QPen(_c("muted"), 3))
        cx, cy = rect.center().x(), rect.center().y() - 8
        painter.drawLine(QPointF(cx - 14, cy), QPointF(cx + 14, cy))
        painter.drawLine(QPointF(cx, cy - 14), QPointF(cx, cy + 14))
        font = QFont()
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_c("muted"))
        painter.drawText(QRectF(rect.left(), cy + 22, rect.width(), 22),
                         Qt.AlignCenter, "Add your file")
        return
    digest = hashlib.md5(preset.id.encode()).digest()
    is_music = preset.category == "Music"
    painter.setPen(Qt.NoPen)
    bars = 28
    bar_w = (rect.width() - 36) / bars
    for i in range(bars):
        level = 0.18 + (digest[i % len(digest)] / 255.0) * 0.72
        if is_music:
            level = 0.35 + 0.3 * ((i % 7) / 7.0)
        height = rect.height() * 0.62 * level
        painter.setBrush(_c("rose" if is_music else "teal"))
        painter.drawRoundedRect(
            QRectF(rect.left() + 18 + i * bar_w + 1,
                   rect.center().y() - height / 2,
                   max(3.0, bar_w - 3), height), 2, 2)


def preset_thumbnail(preset: LibraryPreset) -> QPixmap:
    """Generated preview thumbnail, cached per preset id."""
    cached = _thumb_cache.get(preset.id)
    if cached is not None:
        return cached
    pixmap = QPixmap(_THUMB_W, _THUMB_H)
    pixmap.fill(_c("inset"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    rect = QRectF(0, 0, _THUMB_W, _THUMB_H)
    params = preset.params
    if preset.kind == "transition":
        _draw_transition(painter, rect, str(params.get("style", "")))
    elif preset.kind == "title":
        _scene(painter, rect, "a")
        painter.fillRect(rect, _c("ink", 105))
        size = max(16, min(28, int(params.get("font_size", 54)) // 2))
        sample = str(params.get("text", preset.name))
        if len(sample) > 20 and " " in sample:
            words = sample.split()
            half = len(words) // 2
            sample = (" ".join(words[:half]) + "\n"
                      + " ".join(words[half:]))
            size = max(15, size - 4)
        _sample_text(painter, rect, sample,
                     str(params.get("color_key", "paper")), size,
                     str(params.get("position", "center")),
                     bool(params.get("bold", True)))
    elif preset.kind == "caption":
        _scene(painter, rect, "b")
        animation = str(params.get("animation", "none"))
        _sample_text(
            painter, rect, "the gate opens",
            str(params.get("color_key", "paper")),
            24 if animation == "pop" else 21,
            str(params.get("position", "bottom")),
            bool(params.get("bold", True)),
            boxed=int(params.get("border_style", 1)) == 3,
            highlight_words=2 if animation == "karaoke" else 0)
    elif preset.kind == "effect":
        _draw_effect(painter, rect, preset.id)
    elif preset.kind == "audio":
        _draw_audio(painter, rect, preset)
    else:
        _scene(painter, rect, "a")
    painter.end()
    _thumb_cache[preset.id] = pixmap
    return pixmap


class _CardDelegate(QStyledItemDelegate):
    def __init__(self, panel: "LibraryPanel"):
        super().__init__(panel)
        self._panel = panel

    def sizeHint(self, option, index) -> QSize:
        return QSize(_CARD_W, _CARD_H)

    def paint(self, painter: QPainter, option, index) -> None:
        preset = index.data(Qt.UserRole)
        if preset is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect).adjusted(3, 3, -3, -3)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        painter.setBrush(self._panel.color(
            "raised" if (selected or hover) else "card"))
        painter.setPen(QPen(
            self._panel.color(
                "accent" if selected else "border_strong" if hover
                else "border"), 2 if selected else 1))
        painter.drawRoundedRect(rect, 8, 8)
        thumb = QRectF(rect.left() + 6, rect.top() + 6,
                       rect.width() - 12, (rect.width() - 12) * 9 / 16)
        path = QPainterPath()
        path.addRoundedRect(thumb, 5, 5)
        painter.save()
        painter.setClipPath(path)
        painter.drawPixmap(thumb, preset_thumbnail(preset),
                           QRectF(0, 0, _THUMB_W, _THUMB_H))
        painter.restore()
        if preset.id == self._panel.active_id:
            badge = QRectF(thumb.right() - 58, thumb.top() + 5, 53, 16)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_c("teal"))
            painter.drawRoundedRect(badge, 8, 8)
            font = QFont()
            font.setPixelSize(10)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(_c("ink"))
            painter.drawText(badge, Qt.AlignCenter, "Applied")
        font = QFont()
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(self._panel.color("text"))
        metrics = QFontMetrics(font)
        painter.drawText(
            QRectF(rect.left() + 8, thumb.bottom() + 4,
                   rect.width() - 16, 17),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(preset.name, Qt.ElideRight,
                               int(rect.width() - 16)))
        font.setPixelSize(11)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(self._panel.color("muted"))
        metrics = QFontMetrics(font)
        painter.drawText(
            QRectF(rect.left() + 8, thumb.bottom() + 21,
                   rect.width() - 16, 15),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(preset.subtitle, Qt.ElideRight,
                               int(rect.width() - 16)))
        painter.restore()


class _CardGrid(QListWidget):
    def __init__(self, panel: "LibraryPanel"):
        super().__init__(panel)
        self._panel = panel

    def startDrag(self, actions) -> None:
        item = self.currentItem()
        if item is None:
            return
        preset = item.data(Qt.UserRole)
        payload = {"kind": preset.kind, "id": preset.id}
        payload.update(self._panel.extra_payload())
        mime = QMimeData()
        mime.setData(LIBRARY_MIME, json.dumps(payload).encode("utf-8"))
        mime.setText(preset.name)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(preset_thumbnail(preset).scaled(
            132, 74, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        drag.exec(Qt.CopyAction)


class LibraryPanel(QWidget):
    """Category rail + search + thumbnail cards for one preset kind."""

    presetActivated = Signal(object)   # double-click / Apply / Enter
    presetSelected = Signal(object)

    def __init__(self, title: str, presets: List[LibraryPreset],
                 hint: str = "", parent=None, theme: str = "dark"):
        super().__init__(parent)
        self._tokens = get_tokens(theme)
        self._presets = list(presets)
        self.active_id = ""
        self._extra_payload: Callable[[], Dict] = lambda: {}
        self.setObjectName("libraryPanel")
        self.setStyleSheet(
            "QWidget#libraryPanel { background:" + self._tokens["panel"] + "; }"
            "QLabel#libraryTitle { color:" + self._tokens["text"] + ";"
            " font-size:13px; font-weight:700; letter-spacing:1px; }"
            "QLabel#libraryHint { color:" + self._tokens["muted"] + ";"
            " font-size:11px; }"
            "QLabel#libraryDesc { color:" + self._tokens["muted"] + ";"
            " font-size:11px; }"
            "QLineEdit#librarySearch { background:" + self._tokens["inset"] + ";"
            " color:" + self._tokens["text"] + "; border:1px solid "
            + self._tokens["border"] + "; border-radius:6px; padding:5px 8px; }"
            "QListWidget#libraryRail { background:" + self._tokens["inset"] + ";"
            " color:" + self._tokens["muted"] + "; border:1px solid "
            + self._tokens["border"] + "; border-radius:6px; outline:none; }"
            "QListWidget#libraryRail::item { padding:6px 8px;"
            " border-radius:4px; }"
            "QListWidget#libraryRail::item:selected { background:"
            + self._tokens["clip_video"] + "; color:" + self._tokens["text"] + "; }"
            "QListWidget#libraryRail::item:hover { color:"
            + self._tokens["text"] + "; }"
            "QListWidget#libraryGrid { background:" + self._tokens["inset"] + ";"
            " border:1px solid " + self._tokens["border"] + ";"
            " border-radius:6px; outline:none; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        header = QHBoxLayout()
        title_label = QLabel(title.upper())
        title_label.setObjectName("libraryTitle")
        header.addWidget(title_label)
        header.addStretch()
        self.count_label = QLabel("")
        self.count_label.setObjectName("libraryHint")
        header.addWidget(self.count_label)
        layout.addLayout(header)
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("libraryHint")
            hint_label.setWordWrap(True)
            layout.addWidget(hint_label)

        search_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("librarySearch")
        self.search.setPlaceholderText(f"Search {title.lower()}...")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(f"Search {title}")
        self.search.textChanged.connect(self._refresh)
        search_row.addWidget(self.search, 1)
        self.sort = QComboBox()
        self.sort.setAccessibleName(f"Sort {title}")
        self.sort.addItem("Category", "category")
        self.sort.addItem("Name", "name")
        self.sort.currentIndexChanged.connect(self._refresh)
        search_row.addWidget(self.sort)
        layout.addLayout(search_row)

        body = QHBoxLayout()
        body.setSpacing(8)
        self.rail = QListWidget()
        self.rail.setObjectName("libraryRail")
        self.rail.setFixedWidth(100)
        self.rail.setAccessibleName(f"{title} categories")
        categories = categories_for(self._presets)
        self.rail.addItem(f"All ({len(self._presets)})")
        for category in categories:
            count = sum(1 for p in self._presets
                        if p.category == category)
            item = QListWidgetItem(f"{category} ({count})")
            item.setData(Qt.UserRole, category)
            self.rail.addItem(item)
        self.rail.item(0).setData(Qt.UserRole, "")
        self.rail.setCurrentRow(0)
        self.rail.currentItemChanged.connect(lambda *_: self._refresh())
        self.rail.setSizePolicy(QSizePolicy.Fixed,
                                QSizePolicy.Expanding)
        body.addWidget(self.rail)

        self.grid = _CardGrid(self)
        self.grid.setObjectName("libraryGrid")
        self.grid.setAccessibleName(f"{title} library")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setGridSize(QSize(_CARD_W, _CARD_H))
        self.grid.setSpacing(3)
        self.grid.setDragEnabled(True)
        self.grid.setDragDropMode(QAbstractItemView.DragOnly)
        self.grid.setSelectionMode(QAbstractItemView.SingleSelection)
        self.grid.setMouseTracking(True)
        self.grid.setItemDelegate(_CardDelegate(self))
        self.grid.itemDoubleClicked.connect(
            lambda item: self.presetActivated.emit(
                item.data(Qt.UserRole)))
        self.grid.currentItemChanged.connect(self._selection_changed)
        self.grid.setSizePolicy(QSizePolicy.Expanding,
                                QSizePolicy.Expanding)
        body.addWidget(self.grid, 1)
        layout.addLayout(body, 1)

        self.empty_label = QLabel("No matches. Clear the search or "
                                  "choose another category.")
        self.empty_label.setObjectName("libraryHint")
        self.empty_label.setWordWrap(True)
        self.empty_label.hide()
        layout.addWidget(self.empty_label)

        self.description = QLabel("")
        self.description.setObjectName("libraryDesc")
        self.description.setWordWrap(True)
        self.description.setMinimumHeight(28)
        layout.addWidget(self.description)

        self.footer = QVBoxLayout()
        self.footer.setSpacing(6)
        layout.addLayout(self.footer)

        apply_row = QHBoxLayout()
        apply_row.addStretch()
        self.apply_button = QPushButton("Apply")
        self.apply_button.setAccessibleName(f"Apply selected {title}")
        self.apply_button.clicked.connect(self._apply_current)
        apply_row.addWidget(self.apply_button)
        layout.addLayout(apply_row)
        self._refresh()

    def color(self, name: str) -> QColor:
        return QColor(self._tokens.get(name) or PAINT[name])

    # -- public API -----------------------------------------------------
    def set_extra_payload(self, fn: Callable[[], Dict]) -> None:
        """Extra drag-payload fields (e.g. chosen transition duration)."""
        self._extra_payload = fn

    def extra_payload(self) -> Dict:
        try:
            return dict(self._extra_payload() or {})
        except Exception:
            return {}

    def set_active(self, preset_id: str) -> None:
        self.active_id = preset_id or ""
        self.grid.viewport().update()

    def current_preset(self) -> Optional[LibraryPreset]:
        item = self.grid.currentItem()
        return item.data(Qt.UserRole) if item is not None else None

    def select_preset(self, preset_id: str) -> None:
        for row in range(self.grid.count()):
            item = self.grid.item(row)
            if item.data(Qt.UserRole).id == preset_id:
                self.grid.setCurrentItem(item)
                return

    def visible_presets(self) -> List[LibraryPreset]:
        return [self.grid.item(row).data(Qt.UserRole)
                for row in range(self.grid.count())]

    # -- internals --------------------------------------------------------
    def _apply_current(self) -> None:
        preset = self.current_preset()
        if preset is not None:
            self.presetActivated.emit(preset)

    def _selection_changed(self, current, _previous) -> None:
        preset = current.data(Qt.UserRole) if current is not None else None
        self.description.setText(preset.description if preset else "")
        if preset is not None:
            self.presetSelected.emit(preset)

    def _refresh(self) -> None:
        current = self.current_preset()
        rail_item = self.rail.currentItem()
        category = (rail_item.data(Qt.UserRole)
                    if rail_item is not None else "")
        rows = filter_presets(
            self._presets, query=self.search.text(),
            category=category or "",
            sort=self.sort.currentData() or "category")
        self.grid.clear()
        for preset in rows:
            item = QListWidgetItem(preset.name)
            item.setData(Qt.UserRole, preset)
            item.setToolTip(f"{preset.name}\n{preset.description}")
            item.setSizeHint(QSize(_CARD_W, _CARD_H))
            self.grid.addItem(item)
        self.count_label.setText(
            f"{len(rows)} of {len(self._presets)}")
        self.empty_label.setVisible(not rows)
        if rows:
            target = 0
            if current is not None:
                for row, preset in enumerate(rows):
                    if preset.id == current.id:
                        target = row
                        break
            self.grid.setCurrentRow(target)
        else:
            self.description.setText("")

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._apply_current()
            event.accept()
            return
        super().keyPressEvent(event)
