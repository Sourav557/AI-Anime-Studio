"""Interactive native timeline for the Assemble workspace."""
from __future__ import annotations

import array
import copy
import html
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import wave
import zipfile

from PySide6.QtCore import (
    QBuffer, QByteArray, QElapsedTimer, QEvent, QFileSystemWatcher,
    QMimeData, QPoint, QPointF,
    QRect, QRectF, QSize, Qt,
    QThread, QTimer,
    QUrl, Signal,
)
from PySide6.QtGui import (
    QColor, QDesktopServices, QDrag, QFontMetrics, QIcon, QImage,
    QKeySequence,
    QConicalGradient, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QPolygon,
    QShortcut,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtMultimedia import (
    QAudioFormat, QAudioSink, QMediaDevices, QSoundEffect,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene,
    QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHeaderView,
    QDockWidget,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea,
    QProgressBar, QProgressDialog, QSizePolicy, QSlider, QSpinBox, QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem, QSplitter, QStackedLayout, QStackedWidget,
    QTabBar, QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit,
    QToolButton,
    QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from core.ffmpeg_utils import tool_path
from core.editor.commands import (

    AddClip, ApplyPlan, DeleteClip, DuplicateClip, ProjectSettingsCommand,
    SetClipEffects,
    ReplaceTimeline, ReplaceTimelineState, ReplaceVoice, RippleDeleteClip,
    RippleDeleteClips, SetNarration,
    SplitClip, UndoStack,
)
from core.editor.bin_history import (
    append as append_bin_history, entries as bin_history_entries,
    pop_latest as pop_bin_history, restore_at as restore_bin_history,
)
from core.editor.settings_history import (
    append as append_settings_history,
    append_entries as append_settings_entries,
    entries as settings_history_entries,
    export_entries as export_settings_entries,
    import_entries as import_settings_entries,
    restore_at as restore_settings_history,
)
from core.editor.model import Timeline, TimelineClip
from core.editor.export_queue import (
    clear_queue as clear_export_queue, load_queue as load_export_queue,
    save_queue as save_export_queue,
)
from core.editor.proxy import (build_proxy, proxy_manifest, proxy_path,
                               proxy_status)
from core.editor.recovery import RecoveryJournal
from core.editor.relink import apply_mapping, build_mapping, missing_files
from core.editor.storage import (
    clear_autosave, crashed_session, load_timeline, load_timeline_file,
    mark_session_clean, mark_session_started, recovery_candidates,
    save_timeline,
)
from ui.theme.editor_tokens import EDITOR
from ui.theme.icons import icon, icon_pixmap
from core.ffmpeg_utils import probe, run_ffmpeg
from core.media_engine import MediaCache
from ui.components.inspector_panel import InspectorTabs
from ui.components.native_preview import NativePreviewSurface
from core import telemetry
from ui.theme.tokens import PAINT, TOKENS, TRACK_COLORS, get_tokens

LEFT_GUTTER = 112
RULER_H = 24
TRACK_H = 42
TRACK_GAP = 2
PPS = 48.0


class EffectsDialog(QDialog):
    def __init__(self, effects, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Clip effects")
        form = QFormLayout(self)
        self.brightness = QDoubleSpinBox()
        self.brightness.setRange(-1.0, 1.0)
        self.brightness.setSingleStep(0.05)
        self.contrast = QDoubleSpinBox()
        self.contrast.setRange(0.0, 2.0)
        self.contrast.setSingleStep(0.05)
        self.saturation = QDoubleSpinBox()
        self.saturation.setRange(0.0, 2.0)
        self.saturation.setSingleStep(0.05)
        self.fade_in = QDoubleSpinBox()
        self.fade_in.setRange(0.0, 5.0)
        self.fade_in.setSingleStep(0.1)
        self.fade_out = QDoubleSpinBox()
        self.fade_out.setRange(0.0, 5.0)
        self.fade_out.setSingleStep(0.1)
        self.brightness.setValue(float(effects.get("brightness", 0.0)))
        self.contrast.setValue(float(effects.get("contrast", 1.0)))
        self.saturation.setValue(float(effects.get("saturation", 1.0)))
        self.fade_in.setValue(float(effects.get("fade_in", 0.0)))
        self.fade_out.setValue(float(effects.get("fade_out", 0.0)))
        form.addRow("Brightness", self.brightness)
        form.addRow("Contrast", self.contrast)
        form.addRow("Saturation", self.saturation)
        form.addRow("Fade in (s)", self.fade_in)
        form.addRow("Fade out (s)", self.fade_out)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {
            "brightness": self.brightness.value(),
            "contrast": self.contrast.value(),
            "saturation": self.saturation.value(),
            "fade_in": self.fade_in.value(),
            "fade_out": self.fade_out.value(),
        }


class SafeAreaOverlay(QWidget):
    """Title/action-safe guides drawn over the program monitor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(Qt.NoBrush)
        for inset, color, label in (
            (0.10, QColor(255, 255, 255, 150), "TITLE SAFE"),
            (0.05, QColor(34, 211, 238, 140), "ACTION SAFE"),
        ):
            rect = QRectF(self.rect()).adjusted(
                self.width() * inset, self.height() * inset,
                -self.width() * inset, -self.height() * inset)
            painter.setPen(QPen(color, 1, Qt.DashLine))
            painter.drawRect(rect)
            painter.setPen(color)
            painter.drawText(
                QPointF(rect.left() + 8, rect.top() + 16), label)
        painter.end()


class AudioMeter(QWidget):
    """Horizontal master peak meter for the transport bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0.0
        self.setFixedSize(96, 10)
        self.setToolTip("Master audio peak")

    def set_level(self, level):
        value = max(0.0, min(1.0, float(level)))
        if abs(value - self._level) > 0.01:
            self._level = value
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(PAINT["border"]))
        painter.drawRoundedRect(rect, 4, 4)
        if self._level > 0:
            filled = QRectF(rect.left(), rect.top(),
                            rect.width() * self._level, rect.height())
            gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
            gradient.setColorAt(0.0, QColor(PAINT["teal"]))
            gradient.setColorAt(0.75, QColor(PAINT["amber"]))
            gradient.setColorAt(1.0, QColor(PAINT["danger"]))
            painter.setBrush(gradient)
            painter.drawRoundedRect(filled, 4, 4)
        painter.end()


class ScopesOverlay(QWidget):
    """Live RGB histogram scopes for the program monitor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._r = [0.0] * 64
        self._g = [0.0] * 64
        self._b = [0.0] * 64
        self._luma = [0.0] * 64

    def set_image(self, pixmap):
        if pixmap is None or pixmap.isNull():
            return
        image = pixmap.toImage().convertToFormat(QImage.Format_RGB32)
        counts_r = [0] * 64
        counts_g = [0] * 64
        counts_b = [0] * 64
        counts_l = [0] * 64
        step_x = max(1, image.width() // 96)
        step_y = max(1, image.height() // 72)
        for y in range(0, image.height(), step_y):
            for x in range(0, image.width(), step_x):
                color = image.pixelColor(x, y)
                red, green, blue = color.red(), color.green(), color.blue()
                counts_r[min(63, red // 4)] += 1
                counts_g[min(63, green // 4)] += 1
                counts_b[min(63, blue // 4)] += 1
                luma = int(0.2126 * red + 0.7152 * green + 0.0722 * blue)
                counts_l[min(63, luma // 4)] += 1
        self._r = self._scale(counts_r)
        self._g = self._scale(counts_g)
        self._b = self._scale(counts_b)
        self._luma = self._scale(counts_l)
        self.update()

    @staticmethod
    def _scale(values):
        peak = max(values) or 1
        return [value / peak for value in values]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(5, 5, 10, 205))
        painter.drawRoundedRect(self.rect(), 4, 4)
        painter.setPen(QColor(170, 170, 190))
        painter.drawText(8, 14, "RGB SCOPES")
        left = 8
        width = max(1, self.width() - 16)
        top = 20
        height = max(1, self.height() - 28)
        for values, color in (
            (self._r, QColor(255, 90, 90, 160)),
            (self._g, QColor(80, 220, 130, 160)),
            (self._b, QColor(90, 150, 255, 160)),
        ):
            painter.setPen(QPen(color, 1))
            points = []
            for index, value in enumerate(values):
                x = left + width * index / (len(values) - 1)
                y = top + height * (1.0 - value)
                points.append(QPoint(int(x), int(y)))
            painter.drawPolyline(QPolygon(points))
        painter.setPen(QPen(QColor(230, 230, 240, 190), 1))
        points = []
        for index, value in enumerate(self._luma):
            x = left + width * index / (len(self._luma) - 1)
            y = top + height * (1.0 - value)
            points.append(QPoint(int(x), int(y)))
        painter.drawPolyline(QPolygon(points))


class ColorWheel(QWidget):
    """Small two-axis color wheel used for lift/gamma/gain grading."""

    valueChanged = Signal(float, float)

    def __init__(self, label, parent=None):
        super().__init__(parent)
        self.label = label
        self.setMinimumSize(130, 150)
        self._x = 0.0
        self._y = 0.0

    def set_value(self, x, y):
        self._x = max(-1.0, min(1.0, float(x)))
        self._y = max(-1.0, min(1.0, float(y)))
        self.update()

    def value(self):
        return self._x, self._y

    def _center_radius(self):
        size = min(self.width() - 12, self.height() - 34)
        radius = max(20, size // 2)
        return self.width() // 2, 24 + radius, radius

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center_x, center_y, radius = self._center_radius()
        gradient = QConicalGradient(center_x, center_y, 0)
        for position, color in (
            (0.0, PAINT["danger"]), (0.17, PAINT["caption_hi"]), (0.33, PAINT["teal"]),
            (0.5, PAINT["cyan"]), (0.67, PAINT["accent_text"]), (0.83, PAINT["accent_text"]),
            (1.0, PAINT["danger"]),
        ):
            gradient.setColorAt(position, QColor(color))
        painter.setPen(QPen(QColor(PAINT["border_strong"]), 1))
        painter.setBrush(gradient)
        painter.drawEllipse(
            center_x - radius, center_y - radius, radius * 2, radius * 2)
        painter.setBrush(QColor(20, 20, 30, 165))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(
            center_x - radius // 2, center_y - radius // 2,
            radius, radius)
        marker_x = center_x + self._x * radius * 0.82
        marker_y = center_y + self._y * radius * 0.82
        painter.setBrush(QColor(PAINT["paper"]))
        painter.setPen(QPen(QColor(PAINT["ink"]), 2))
        painter.drawEllipse(QPoint(int(marker_x), int(marker_y)), 5, 5)
        painter.setPen(QColor(PAINT["muted"]))
        painter.drawText(0, 14, self.label)

    def _update_from_pos(self, point):
        center_x, center_y, radius = self._center_radius()
        self._x = max(-1.0, min(1.0, (point.x() - center_x) / radius))
        self._y = max(-1.0, min(1.0, (point.y() - center_y) / radius))
        length = (self._x ** 2 + self._y ** 2) ** 0.5
        if length > 1.0:
            self._x /= length
            self._y /= length
        self.valueChanged.emit(self._x, self._y)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._update_from_pos(event.pos())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._update_from_pos(event.pos())


class ColorWheelsDialog(QDialog):
    """Visual shadows/midtones/highlights grading wheels."""

    ROWS = (
        ("Shadows", "shadows"),
        ("Midtones", "midtones"),
        ("Highlights", "highlights"),
    )

    def __init__(self, effects, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Color wheels")
        self.setMinimumSize(470, 260)
        self.wheels = {}
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Drag each wheel. Red/blue is horizontal; green/magenta is vertical.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        row = QHBoxLayout()
        for label, key in self.ROWS:
            wheel = ColorWheel(label)
            red = float(effects.get(f"{key}_r", 0.0) or 0.0)
            green = float(effects.get(f"{key}_g", 0.0) or 0.0)
            blue = float(effects.get(f"{key}_b", 0.0) or 0.0)
            wheel.set_value((red - blue) * 1.4, -green * 1.4)
            self.wheels[key] = wheel
            row.addWidget(wheel)
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        buttons.addButton(reset, QDialogButtonBox.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def reset(self):
        for wheel in self.wheels.values():
            wheel.set_value(0.0, 0.0)

    def values(self):
        result = {}
        for key, wheel in self.wheels.items():
            x, y = wheel.value()
            result[f"{key}_r"] = x * 0.6
            result[f"{key}_b"] = -x * 0.6
            result[f"{key}_g"] = -y * 0.6
        return result


class ColorBalanceDialog(QDialog):
    """Three-way color balance controls for shadows, mids and highlights."""

    ROWS = (
        ("Shadows", ("shadows_r", "shadows_g", "shadows_b")),
        ("Midtones", ("midtones_r", "midtones_g", "midtones_b")),
        ("Highlights", ("highlights_r", "highlights_g", "highlights_b")),
    )

    def __init__(self, effects, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Color balance")
        self.setMinimumWidth(360)
        self.fields = {}
        layout = QVBoxLayout(self)
        intro = QLabel("Balance red, green and blue in each tonal range.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        grid = QGridLayout()
        grid.addWidget(QLabel("Range"), 0, 0)
        for column, name in enumerate(("Red", "Green", "Blue"), 1):
            grid.addWidget(QLabel(name), 0, column)
        for row, (label, keys) in enumerate(self.ROWS, 1):
            grid.addWidget(QLabel(label), row, 0)
            for column, key in enumerate(keys, 1):
                spin = QDoubleSpinBox()
                spin.setRange(-100, 100)
                spin.setDecimals(0)
                spin.setSingleStep(5)
                spin.setValue(
                    float(effects.get(key, 0.0) or 0.0) * 100.0)
                self.fields[key] = spin
                grid.addWidget(spin, row, column)
        layout.addLayout(grid)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        buttons.addButton(reset, QDialogButtonBox.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def reset(self):
        for spin in self.fields.values():
            spin.setValue(0)

    def values(self):
        return {key: spin.value() / 100.0
                for key, spin in self.fields.items()}


class VolumeKeyframesDialog(QDialog):
    def __init__(self, keyframes, playhead, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Volume keyframes")
        self.playhead = playhead
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedHeight(140)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.time = QDoubleSpinBox()
        self.time.setRange(0, 3600)
        self.time.setDecimals(3)
        self.time.setValue(max(0.0, playhead))
        self.value = QDoubleSpinBox()
        self.value.setRange(0, 2)
        self.value.setDecimals(2)
        self.value.setValue(1.0)
        form.addRow("Time (s from clip)", self.time)
        form.addRow("Volume", self.value)
        layout.addLayout(form)
        row = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(self.add_point)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_point)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for point in keyframes:
            self._add_row(point["time"], point["value"])

    def _add_row(self, time_value, volume):
        item = QListWidgetItem(f"{time_value:.3f}s  -------  {volume:.2f}")
        item.setData(Qt.UserRole, (float(time_value), float(volume)))
        self.list.addItem(item)

    def add_point(self):
        self._add_row(self.time.value(), self.value.value())

    def remove_point(self):
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)

    def values(self):
        points = [self.list.item(i).data(Qt.UserRole)
                  for i in range(self.list.count())]
        return [{"time": time_value, "value": volume}
                for time_value, volume in sorted(points)]


class OpacityKeyframesDialog(QDialog):
    def __init__(self, keyframes, playhead, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Overlay opacity keyframes")
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedHeight(140)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.time = QDoubleSpinBox()
        self.time.setRange(0, 3600)
        self.time.setDecimals(3)
        self.time.setValue(max(0.0, playhead))
        self.value = QDoubleSpinBox()
        self.value.setRange(0.0, 1.0)
        self.value.setDecimals(2)
        self.value.setValue(1.0)
        form.addRow("Time (s from clip)", self.time)
        form.addRow("Opacity", self.value)
        layout.addLayout(form)
        row = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(self.add_point)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_point)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for point in keyframes:
            self._add_row(point["time"], point["value"])

    def _add_row(self, time_value, opacity):
        item = QListWidgetItem(f"{time_value:.3f}s  -------  {opacity:.2f}")
        item.setData(Qt.UserRole, (float(time_value), float(opacity)))
        self.list.addItem(item)

    def add_point(self):
        self._add_row(self.time.value(), self.value.value())

    def remove_point(self):
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)

    def values(self):
        points = [self.list.item(i).data(Qt.UserRole)
                  for i in range(self.list.count())]
        return [{"time": time_value, "value": opacity}
                for time_value, opacity in sorted(points)]


class PositionKeyframesDialog(QDialog):
    def __init__(self, keyframes, playhead, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Overlay position keyframes")
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedHeight(150)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.time = QDoubleSpinBox()
        self.time.setRange(0, 3600)
        self.time.setDecimals(3)
        self.time.setValue(max(0.0, playhead))
        self.x = QDoubleSpinBox()
        self.x.setRange(-3000, 3000)
        self.x.setDecimals(0)
        self.y = QDoubleSpinBox()
        self.y.setRange(-3000, 3000)
        self.y.setDecimals(0)
        form.addRow("Time (s from clip)", self.time)
        form.addRow("X offset", self.x)
        form.addRow("Y offset", self.y)
        layout.addLayout(form)
        row = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(self.add_point)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_point)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for point in keyframes:
            self._add_row(point["time"], point.get("x", 0), point.get("y", 0))

    def _add_row(self, time_value, x_value, y_value):
        item = QListWidgetItem(
            f"{time_value:.3f}s  -------  x={x_value:.0f}, y={y_value:.0f}")
        item.setData(Qt.UserRole, (float(time_value), float(x_value),
                                   float(y_value)))
        self.list.addItem(item)

    def add_point(self):
        self._add_row(self.time.value(), self.x.value(), self.y.value())

    def remove_point(self):
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)

    def values(self):
        points = [self.list.item(i).data(Qt.UserRole)
                  for i in range(self.list.count())]
        return [{"time": time_value, "x": x_value, "y": y_value}
                for time_value, x_value, y_value in sorted(points)]


class ScaleKeyframesDialog(QDialog):
    def __init__(self, keyframes, playhead, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Overlay scale keyframes")
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedHeight(140)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.time = QDoubleSpinBox()
        self.time.setRange(0, 3600)
        self.time.setDecimals(3)
        self.time.setValue(max(0.0, playhead))
        self.scale = QDoubleSpinBox()
        self.scale.setRange(1.0, 3.0)
        self.scale.setSingleStep(0.05)
        self.scale.setValue(1.0)
        form.addRow("Time (s from clip)", self.time)
        form.addRow("Scale (zoom in)", self.scale)
        layout.addLayout(form)
        row = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(self.add_point)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_point)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for point in keyframes:
            self._add_row(point["time"], point["value"])

    def _add_row(self, time_value, scale):
        item = QListWidgetItem(f"{time_value:.3f}s  -------  {scale:.2f}x")
        item.setData(Qt.UserRole, (float(time_value), float(scale)))
        self.list.addItem(item)

    def add_point(self):
        self._add_row(self.time.value(), self.scale.value())

    def remove_point(self):
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)

    def values(self):
        points = [self.list.item(i).data(Qt.UserRole)
                  for i in range(self.list.count())]
        return [{"time": time_value, "value": scale}
                for time_value, scale in sorted(points)]


class CaptionStyleDialog(QDialog):
    PRESETS = {
        "Clean white": {"font_size": 54, "position": "bottom",
                        "color": PAINT["paper"]},
        "Bold yellow": {"font_size": 64, "position": "center",
                        "color": PAINT["caption_hi"]},
        "Minimal top": {"font_size": 44, "position": "top",
                        "color": PAINT["text"]},
        "High contrast": {"font_size": 58, "position": "bottom",
                          "color": PAINT["paper"]},
    }

    def __init__(self, style, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Caption style")
        self._color = style.get("color", PAINT["paper"])
        form = QFormLayout(self)
        self.preset = QComboBox()
        self.preset.addItem("Custom", "")
        for name in self.PRESETS:
            self.preset.addItem(name, name)
        self.preset.currentIndexChanged.connect(self.apply_preset)
        form.addRow("Preset", self.preset)
        self.font_size = QSpinBox()
        self.font_size.setRange(16, 120)
        self.font_size.setValue(int(style.get("font_size", 54)))
        self.position = QComboBox()
        self.position.addItems(["bottom", "center", "top"])
        self.position.setCurrentText(style.get("position", "bottom"))
        self.btn_color = QPushButton(self._color)
        self.btn_color.clicked.connect(self.pick_color)
        form.addRow("Font size", self.font_size)
        form.addRow("Position", self.position)
        form.addRow("Color", self.btn_color)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def apply_preset(self, _index=None):
        name = self.preset.currentData()
        preset = self.PRESETS.get(name)
        if not preset:
            return
        self.font_size.setValue(int(preset["font_size"]))
        self.position.setCurrentText(str(preset["position"]))
        self._color = str(preset["color"])
        self.btn_color.setText(self._color)

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self._color), self)
        if color.isValid():
            self._color = color.name()
            self.btn_color.setText(self._color)
            self.preset.setCurrentIndex(0)

    def values(self):
        return {"font_size": self.font_size.value(),
                "position": self.position.currentText(),
                "color": self._color}


class TitleDialog(QDialog):
    PRESETS = {
        "Lower third": {"font_size": 46, "position": "bottom",
                        "color": PAINT["paper"]},
        "Big center": {"font_size": 72, "position": "center",
                       "color": PAINT["caption_hi"]},
        "Minimal top": {"font_size": 42, "position": "top",
                        "color": PAINT["text"]},
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add title")
        self.resize(380, 180)
        form = QFormLayout(self)
        self.text = QLineEdit()
        self.text.setPlaceholderText("Title text")
        self.preset = QComboBox()
        self.preset.addItems(list(self.PRESETS))
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.5, 30.0)
        self.duration.setValue(3.0)
        self.duration.setSuffix(" s")
        form.addRow("Text", self.text)
        form.addRow("Preset", self.preset)
        form.addRow("Duration", self.duration)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        name = self.preset.currentText()
        style = dict(self.PRESETS[name])
        return self.text.text().strip(), style, self.duration.value()


class CurveCanvas(QWidget):
    """Interactive polyline for keyframe time/value editing."""
    changed = Signal()

    def __init__(self, points, duration, minimum, maximum, parent=None):
        super().__init__(parent)
        self.points = points
        self.duration = max(0.1, duration)
        self.minimum = minimum
        self.maximum = maximum
        self.selected = -1
        self.setObjectName("curveCanvas")
        self.setStyleSheet(('QWidget#curveCanvas { background:' + PAINT["inset"] + '; }'))
        self.setMinimumSize(420, 210)
        self.setMouseTracking(True)

    def _position(self, point):
        pad = 18
        width = max(1, self.width() - pad * 2)
        height = max(1, self.height() - pad * 2)
        x = pad + (max(0.0, min(self.duration, float(point["time"])))
                   / self.duration) * width
        span = self.maximum - self.minimum
        value = max(self.minimum, min(self.maximum, float(point["value"])))
        y = pad + height - ((value - self.minimum) / span) * height
        return QPoint(int(x), int(y))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(PAINT["inset"]))
        painter.setPen(QPen(QColor(PAINT["border"]), 1))
        for index in range(1, 5):
            y = int(self.height() * index / 5)
            painter.drawLine(18, y, self.width() - 18, y)
        painter.setPen(QPen(QColor(PAINT["accent"]), 2))
        if len(self.points) > 1:
            painter.drawPolyline(QPolygon([
                self._position(point) for point in self.points]))
        for index, point in enumerate(self.points):
            position = self._position(point)
            painter.setBrush(QColor(PAINT["cyan"] if index == self.selected
                                    else PAINT["accent"]))
            painter.setPen(QPen(QColor(PAINT["paper"]), 1))
            painter.drawEllipse(position, 5, 5)
        painter.setPen(QColor(PAINT["faint"]))
        painter.drawText(20, self.height() - 4,
                         f"{self.minimum:g} to {self.maximum:g}")

    def _hit(self, position):
        for index, point in enumerate(self.points):
            if (self._position(point) - position).manhattanLength() <= 14:
                return index
        return -1

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selected = self._hit(event.position().toPoint())
            self.update()

    def mouseMoveEvent(self, event):
        if self.selected < 0 or not (event.buttons() & Qt.LeftButton):
            return
        pad = 18
        width = max(1, self.width() - pad * 2)
        height = max(1, self.height() - pad * 2)
        x = max(pad, min(self.width() - pad, event.position().x()))
        y = max(pad, min(self.height() - pad, event.position().y()))
        self.points[self.selected]["time"] = round(
            (x - pad) / width * self.duration, 3)
        span = self.maximum - self.minimum
        self.points[self.selected]["value"] = round(
            self.minimum + (1 - (y - pad) / height) * span, 3)
        self.changed.emit()
        self.update()

    def add_point(self):
        middle = (self.minimum + self.maximum) / 2
        self.points.append({"time": self.duration / 2, "value": middle})
        self.points.sort(key=lambda point: point["time"])
        self.selected = len(self.points) - 1
        self.changed.emit()
        self.update()

    def remove_point(self):
        if 0 <= self.selected < len(self.points):
            self.points.pop(self.selected)
            self.selected = -1
            self.changed.emit()
            self.update()


class CurveEditorDialog(QDialog):
    def __init__(self, clip, parent=None):
        super().__init__(parent)
        self.clip = clip
        self.setWindowTitle("Keyframe curve editor")
        self.resize(620, 430)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QComboBox { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:5px; padding:4px 8px; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 14px; }'))
        self.fields = {
            "Volume": ("volume_keyframes", 0.0, 2.0),
            "Opacity": ("opacity_keyframes", 0.0, 1.0),
            "Scale": ("scale_keyframes", 1.0, 3.0),
            "Speed": ("speed_keyframes", 0.25, 4.0),
            "Position X": ("position_keyframes", -4000.0, 4000.0, "x"),
            "Position Y": ("position_keyframes", -4000.0, 4000.0, "y"),
        }
        self._loaded = {}
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Curve"))
        self.combo = QComboBox()
        self.combo.addItems(list(self.fields))
        row.addWidget(self.combo)
        row.addStretch()
        layout.addLayout(row)
        self.canvas = CurveCanvas([], clip.duration, 0.0, 2.0)
        layout.addWidget(self.canvas, 1)
        buttons_row = QHBoxLayout()
        add = QPushButton("Add point")
        add.clicked.connect(self.canvas.add_point)
        remove = QPushButton("Remove point")
        remove.clicked.connect(self.canvas.remove_point)
        buttons_row.addWidget(add)
        buttons_row.addWidget(remove)
        buttons_row.addStretch()
        layout.addLayout(buttons_row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.combo.currentTextChanged.connect(self._switch)
        self._switch(self.combo.currentText())

    def _switch(self, name):
        old = getattr(self, "_active", None)
        if old:
            self._loaded[old] = copy.deepcopy(self.canvas.points)
        field = self.fields[name]
        attr, minimum, maximum = field[:3]
        axis = field[3] if len(field) > 3 else None
        if axis:
            raw = copy.deepcopy(getattr(self.clip, attr) or [])
            for sibling in ("Position X", "Position Y"):
                if sibling not in self._loaded:
                    sibling_axis = self.fields[sibling][3]
                    self._loaded[sibling] = [
                        {"time": item["time"],
                         "value": float(item.get(sibling_axis, 0.0))}
                        for item in raw]
        points = self._loaded.get(name)
        if points is None:
            raw = copy.deepcopy(getattr(self.clip, attr) or [])
            if axis:
                points = [{"time": item["time"],
                           "value": float(item.get(axis, 0.0))}
                          for item in raw]
            else:
                points = raw
        self.canvas.points = points
        self.canvas.minimum = minimum
        self.canvas.maximum = maximum
        self.canvas.selected = -1
        self.canvas.update()
        self._active = name

    def values(self):
        self._loaded[self.combo.currentText()] = copy.deepcopy(
            self.canvas.points)
        name = self.combo.currentText()
        field = self.fields[name]
        attr = field[0]
        if len(field) > 3:
            x_points = self._loaded.get("Position X", [])
            y_points = self._loaded.get("Position Y", [])
            merged = {}
            for item in x_points:
                merged[round(float(item["time"]), 3)] = {
                    "time": round(float(item["time"]), 3),
                    "x": float(item["value"]), "y": 0.0}
            for item in y_points:
                key = round(float(item["time"]), 3)
                entry = merged.setdefault(
                    key, {"time": key, "x": 0.0, "y": 0.0})
                entry["y"] = float(item["value"])
            return attr, [merged[key] for key in sorted(merged)]
        return attr, self._loaded[name]


class AssembleTourDialog(QDialog):
    PAGES = (
        ("1 -- Build your library", "folder",
         "Import video, audio, or comic pages. Filter the library with "
         "All, Video, Audio, and Images. Drag a card onto the timeline, "
         "or double-click it.",
         "Tip: proxies keep video scrubbing fast."),
        ("2 -- Preview with confidence", "play",
         "Use Play, Prev, and Next under the Program Monitor. Space plays "
         "or pauses. The preview is audio-synced and the timecode shows "
         "your exact position.",
         "Tip: comma and period step one frame."),
        ("3 -- Shape the story", "sparkles",
         "Select a clip to open the Inspector. Apply effects, transitions, "
         "and keyframes. Use Add Clip, Add Audio, and Add Caption in the "
         "timeline toolbar.",
         "Tip: Shift+Delete ripple deletes and closes the gap."),
        ("4 -- Finish and export", "captions",
         "Trim and arrange on four tracks. V hides visuals, M mutes audio, "
         "and L locks a track. Export Video lets you choose resolution, "
         "frame rate, quality, and destination.",
         "Tip: press F1 any time for searchable help."),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Assemble quick tour")
        self.resize(600, 430)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:7px 16px; font-weight:600; }" +
            ('QPushButton#tourPrimary { background:' + PAINT["accent"] + '; border:none; }'))
        self.stack = QStackedWidget()
        for title, icon_name, body, tip in self.PAGES:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(24, 20, 24, 20)
            icon_label = QLabel()
            icon_label.setPixmap(icon(icon_name, PAINT["accent"], 42).pixmap(42, 42))
            layout.addWidget(icon_label)
            heading = QLabel(title)
            heading.setStyleSheet(
                ('font-size:20px; font-weight:700; color:' + PAINT["text"] + ';'))
            layout.addWidget(heading)
            text = QLabel(body)
            text.setWordWrap(True)
            text.setStyleSheet(('color:' + PAINT["muted"] + '; font-size:13px;'))
            layout.addWidget(text)
            hint = QLabel(tip)
            hint.setWordWrap(True)
            hint.setStyleSheet(
                ('color:' + PAINT["muted"] + '; font-size:12px; padding-top:10px;'))
            layout.addWidget(hint)
            layout.addStretch()
            self.stack.addWidget(page)
        root = QVBoxLayout(self)
        root.addWidget(self.stack, 1)
        nav = QHBoxLayout()
        self.step_label = QLabel()
        self.step_label.setStyleSheet(('color:' + PAINT["faint"] + ';'))
        nav.addWidget(self.step_label)
        nav.addStretch()
        self.back = QPushButton("Back")
        self.back.clicked.connect(self._back)
        self.next = QPushButton("Next")
        self.next.setObjectName("tourPrimary")
        self.next.clicked.connect(self._next)
        close = QPushButton("Skip")
        close.clicked.connect(self.reject)
        nav.addWidget(close)
        nav.addWidget(self.back)
        nav.addWidget(self.next)
        root.addLayout(nav)
        self._page = 0
        self._update()

    def _update(self):
        self.stack.setCurrentIndex(self._page)
        self.step_label.setText(
            f"Step {self._page + 1} of {len(self.PAGES)}")
        self.back.setEnabled(self._page > 0)
        self.next.setText(
            "Start editing" if self._page == len(self.PAGES) - 1 else "Next")

    def _back(self):
        self._page = max(0, self._page - 1)
        self._update()

    def _next(self):
        if self._page >= len(self.PAGES) - 1:
            self.accept()
            return
        self._page += 1
        self._update()


class AssembleHelpDialog(QDialog):
    ENTRIES = (
        ("PLAYBACK", ""),
        ("Space", "Play or pause the sequence"),
        ("J / K / L", "Reverse / stop / forward; press again for 2x and 4x"),
        ("M", "Add a timeline marker"),
        (", / .", "Step one frame backward / forward"),
        ("Drag ruler", "Scrub the playhead"),
        ("EDITING", ""),
        ("S", "Split the selected clip at the playhead"),
        ("Delete", "Delete the selected clip"),
        ("Shift+Delete", "Ripple delete and close the gap"),
        ("Ctrl+Z", "Undo"),
        ("Ctrl+Shift+Z", "Redo"),
        ("Ctrl+C / Ctrl+V", "Copy / paste a clip"),
        ("Ctrl+D", "Duplicate a clip"),
        ("Drag clip edge", "Trim the in or out point"),
        ("Drag clip", "Move the clip; snaps to nearby edges"),
        ("TRACKS", ""),
        ("V", "Click the track header to show or hide visuals"),
        ("M", "Click the Audio header to mute or unmute"),
        ("L", "Click the track header to lock or unlock editing"),
        ("Drag keyframe dot", "Retime a keyframe on the timeline"),
        ("EXPORT", ""),
        ("Export Video", "Choose resolution, frame rate, quality and path"),
        ("F1", "Open this Assemble help"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Assemble help")
        self.resize(580, 560)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLineEdit { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:7px 10px; }" +
            ('QListWidget { background:' + PAINT["inset"] + '; color:' + PAINT["muted"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:6px; }') +
            "QListWidget::item { padding:6px 8px; }" +
            ('QListWidget::item:selected { background:' + PAINT["clip_video"] + '; color:#fff; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:6px 14px; }")
        layout = QVBoxLayout(self)
        title = QLabel("Assemble help")
        title.setObjectName("title")
        layout.addWidget(title)
        subtitle = QLabel(
            "Search a shortcut or action. Hover controls for the same hints.")
        subtitle.setStyleSheet(('color:' + PAINT["muted"] + ';'))
        layout.addWidget(subtitle)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search shortcuts and actions...")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        for keys, description in self.ENTRIES:
            if not description:
                item = QListWidgetItem(keys)
                item.setFlags(Qt.NoItemFlags)
                item.setForeground(QColor(PAINT["accent"]))
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            else:
                item = QListWidgetItem(f"{keys:<18}  {description}")
            self.list.addItem(item)
        layout.addWidget(self.list, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _filter(self, query):
        query = query.strip().lower()
        for index in range(self.list.count()):
            item = self.list.item(index)
            is_header = item.flags() == Qt.NoItemFlags
            item.setHidden(bool(query) and (
                is_header or query not in item.text().lower()))


class AutoEditWorker(QThread):
    """Background Auto Edit: deterministic pro orchestrator, offline-first.

    Builds a typed edit plan (ops grouped by editing skill, transition
    grammar per boundary) without blocking the UI thread. The plan is
    reviewed in a summary dialog before anything is applied, and the
    apply is a single undo step.
    """
    progress = Signal(str)
    done = Signal(object, object)  # (new_timeline, EditPlan)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, project, timeline, project_path, parent=None):
        super().__init__(parent)
        self.project = project
        self.timeline = copy.deepcopy(timeline)
        self.project_path = project_path
        self._cancel_event = threading.Event()

    def cancel(self):
        self._cancel_event.set()

    def run(self):
        try:
            from core.agent.auto_edit import apply_auto_edit
            self.progress.emit("Auto Edit: analyzing story beats...")
            new_timeline, plan = apply_auto_edit(
                self.timeline, self.project,
                progress=lambda stage: self.progress.emit(
                    f"Auto Edit: {stage}..."),
                cancel_event=self._cancel_event)
            if self._cancel_event.is_set():
                self.cancelled.emit()
                return
            self.done.emit(new_timeline, plan)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class AgentWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, settings, project, project_path, timeline, prompt,
                 style, constraints, autopilot, vision=False, parent=None):
        super().__init__(parent)
        self.settings = dict(settings)
        self.project = project
        self.project_path = project_path
        self.timeline = Timeline.from_dict(timeline.to_dict())
        self.prompt = prompt
        self.style = style
        self.constraints = constraints
        self.autopilot = autopilot
        self.vision = vision

    def run(self):
        try:
            from core.agent import RecapAgent
            from core.agent.heuristic import critique_heuristic
            from core.agent.session import AgentSession
            from core.ai.script import get_provider
            provider_name = str(self.settings.get("llm") or "ollama")
            key_names = {
                "anthropic": ("anthropic_key", "anthropic_api_key"),
                "openai": ("openai_key", "openai_api_key"),
                "openrouter": ("openrouter_key", "openrouter_api_key"),
                "deepseek": ("deepseek_key", "deepseek_api_key"),
                "gemini": ("gemini_key", "gemini_api_key", "google_api_key"),
                "omniroute": ("omniroute_api_key", "omniroute_key"),
            }
            key = next(
                (self.settings.get(name)
                 for name in key_names.get(provider_name, ())
                 if self.settings.get(name)),
                None,
            )
            provider = get_provider(
                provider_name,
                model=self.settings.get("model"),
                base_url=self.settings.get("api_base_url"),
                api_key=key or None)
            session = AgentSession(self.project_path)
            result = RecapAgent(provider, session).run(
                self.prompt, self.project, self.timeline,
                style=self.style, constraints=self.constraints,
                autopilot=self.autopilot,
                max_rounds=2 if self.autopilot else 1,
                max_candidates=2 if self.autopilot else 1,
                vision_provider=provider if self.vision else None,
                enable_vision=self.vision,
                project_path=self.project_path,
                max_repairs=2 if self.autopilot else 1,
                critic_min_score=6.5,
                frame_critic=critique_heuristic)
            self.done.emit(result)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class AgentDialog(QDialog):
    """Chat surface for the recap-editing agent."""

    def __init__(self, view, parent=None):
        super().__init__(parent or view)
        self.view = view
        self._worker = None
        self._result = None
        self._applied = False
        self.setWindowTitle("Recap Copilot")
        self.resize(760, 660)
        layout = QVBoxLayout(self)
        title = QLabel("RECAP COPILOT")
        title.setStyleSheet("font-size:17px; font-weight:700;")
        layout.addWidget(title)
        provider = str(view.project.settings.get("llm", "mock"))
        model = str(view.project.settings.get("model", ""))
        hint = QLabel(
            f"Provider: {provider} | Model: {model or 'default'}. "
            "The agent edits the current timeline through typed tools.")
        hint.setObjectName("agentHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        memory_row = QHBoxLayout()
        memory_row.addStretch()
        skills = QPushButton("Skills")
        skills.clicked.connect(self.open_skills)
        memory_row.addWidget(skills)
        memory = QPushButton("Series memory...")
        memory.clicked.connect(self.open_memory)
        memory_row.addWidget(memory)
        layout.addLayout(memory_row)

        style_row = QFormLayout()
        style_row.setHorizontalSpacing(8)
        style_row.setVerticalSpacing(6)
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.0, 7200.0)
        self.duration.setDecimals(1)
        self.duration.setValue(float(view.timeline.duration))
        style_row.addRow("Target seconds", self.duration)
        self.pacing = QComboBox()
        self.pacing.addItems(["fast", "balanced", "slow"])
        style_row.addRow("Pacing", self.pacing)
        self.language = QLineEdit(
            str(view.project.settings.get("language", "")))
        style_row.addRow("Language", self.language)
        self.spoilers = QLineEdit()
        self.spoilers.setPlaceholderText("comma separated")
        style_row.addRow("No-spoiler terms", self.spoilers)
        layout.addLayout(style_row)

        self.transcript = QPlainTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText(
            "Ask for edits. Example: tighten the first 10 seconds, "
            "add bold yellow captions, and keep it under 60 seconds.")
        layout.addWidget(self.transcript, 1)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode"))
        self.mode = QComboBox()
        self.mode.addItem("Copilot - review before apply", False)
        self.mode.addItem("Autopilot - apply and verify", True)
        mode_row.addWidget(self.mode, 1)
        layout.addLayout(mode_row)
        action_row = QHBoxLayout()
        self.vision = QCheckBox("Visual critic")
        self.vision.setToolTip(
            "Render a 360p proxy and ask a vision model to review frames. "
            "Adds render time.")
        self.vision.setChecked(False)
        action_row.addWidget(self.vision)
        action_row.addStretch()
        self.btn_discard = QPushButton("Discard")
        self.btn_discard.setEnabled(False)
        self.btn_discard.setToolTip("Reject this plan and teach the agent")
        self.btn_discard.clicked.connect(self.discard_result)
        action_row.addWidget(self.btn_discard)
        self.btn_apply = QPushButton("Apply")
        self.btn_apply.setObjectName("agentPrimary")
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self.apply_result)
        action_row.addWidget(self.btn_apply)
        layout.addLayout(action_row)

        input_row = QHBoxLayout()
        self.input = QPlainTextEdit()
        self.input.setMaximumHeight(74)
        self.input.setPlaceholderText(
            "Make this recap faster, add yellow captions, "
            "dark cinematic grade, no episode 2 spoilers...")
        input_row.addWidget(self.input, 1)
        self.btn_send = QPushButton("Send")
        self.btn_send.setObjectName("agentPrimary")
        self.btn_send.clicked.connect(self.send)
        input_row.addWidget(self.btn_send)
        layout.addLayout(input_row)
        self.status = QLabel("Ready")
        self.status.setObjectName("agentHint")
        layout.addWidget(self.status)

    def open_skills(self):
        SkillTrainerDialog(self.view, self).exec()

    def open_memory(self):
        dialog = SeriesMemoryDialog(self.view, self)
        if dialog.exec() == QDialog.Accepted:
            self._append(
                "Series memory updated; blocked terms apply on the next run.")
            self.status.setText("Series memory saved")

    def _append(self, text):
        self.transcript.appendPlainText(text)
        self.transcript.verticalScrollBar().setValue(
            self.transcript.verticalScrollBar().maximum())

    def send(self):
        prompt = self.input.toPlainText().strip()
        if not prompt:
            return
        provider = str(self.view.project.settings.get("llm", "ollama"))
        if provider == "mock":
            QMessageBox.information(
                self, "Recap Copilot",
                "Choose a real AI provider in Settings first.")
            return
        if self._worker is not None:
            return
        style = {
            "pacing": self.pacing.currentText(),
            "language": self.language.text().strip(),
            "target_duration": self.duration.value() or None,
        }
        constraints = {
            "target_duration": self.duration.value() or None,
            "duration_tolerance": 2.0,
            "language": style["language"],
            "forbidden_terms": [
                term.strip() for term in self.spoilers.text().split(",")
                if term.strip()],
        }
        self._append("You: " + prompt)
        self.input.clear()
        self.btn_send.setEnabled(False)
        self.btn_apply.setEnabled(False)
        self.status.setText("Planning...")
        self._worker = AgentWorker(
            self.view.project.settings, self.view.project,
            self.view.project_path, self.view.timeline, prompt, style,
            constraints, bool(self.mode.currentData()),
            vision=self.vision.isChecked(), parent=self)
        self._worker.done.connect(self._done)
        self._worker.failed.connect(self._failed)
        self._worker.finished.connect(self._finished)
        self._worker.start()

    def _finished(self):
        self._worker = None
        self.btn_send.setEnabled(True)

    def _failed(self, message):
        self._append("Agent error: " + message)
        self.status.setText("Failed")

    def _done(self, result):
        self._result = result
        self._applied = False
        # Every new plan needs its own diff review; a confirmation for a
        # previous plan must never carry over.
        self._review_confirmed = False
        self._append("Agent: " + (result.message or result.summary or "Plan ready"))
        if result.summary:
            self._append("\nPlan: " + result.summary)
        if result.blueprint:
            sections = ", ".join(
                f"{item.get('name')} {item.get('seconds', 0):g}s"
                for item in result.blueprint.get("sections", []))
            self._append(f"Blueprint: {sections}")
            hook = result.blueprint.get("hook") or {}
            if hook:
                self._append(
                    f"Hook: {hook.get('beat_id')} ({hook.get('reason', '')})")
        if result.rhythm:
            self._append(
                f"Rhythm: {result.rhythm.get('target_cut_interval')}s cuts, "
                f"{result.rhythm.get('bpm')} BPM "
                f"({result.rhythm.get('bpm_source', 'style')})")
        if result.series_memory:
            self._append(
                "Series memory: "
                f"{len(result.series_memory.get('prior_episodes', []))} prior "
                "episode(s), "
                f"{len(result.series_memory.get('blocked_terms', []))} "
                "blocked term(s)")
        if result.continuity:
            count = len(result.continuity.get("issues", []))
            self._append(f"Continuity: {count} note(s)")
        if result.overlay_safety:
            count = len(result.overlay_safety.get("issues", []))
            self._append(f"Overlay safety: {count} note(s)")
        if result.changes:
            self._append("\nChanges:")
            for change in result.changes:
                self._append("  - " + change)
        if result.critic:
            scores = result.critic.get("scores", {})
            self._append(
                "\nVisual critic: "
                + ", ".join(f"{k} {v:g}" for k, v in scores.items())
                + f" | weighted {result.critic.get('weighted', 0):g}/10"
                + f" | {result.critic.get('verdict', 'pass')}")
        if result.issues:
            self._append("\nIssues:")
            for issue in result.issues:
                self._append(f"  - {issue.get('message', issue)}")
        if result.preflight and (result.preflight.get("relinked")
                                 or result.preflight.get("removed")
                                 or result.preflight.get("caption_fixes")):
            self._append(
                "Preflight: "
                f"{result.preflight.get('relinked', 0)} relinked, "
                f"{len(result.preflight.get('removed', []))} removed, "
                f"{result.preflight.get('caption_fixes', 0)} caption fix(es)")
        if result.learning_context:
            learned = result.learning_context
            self._append(
                "Learning: "
                f"{learned.get('decisions', 0)} decision(s), "
                f"acceptance {learned.get('acceptance_rate', 'new')}.")
        self.status.setText(
            f"Artifacts: {result.session_dir}" if result.session_dir else "Plan ready")
        if result.changes and not any(
                issue.get("severity") == "error" for issue in result.issues):
            self.btn_discard.setEnabled(True)
            if self.mode.currentData():
                from core.agent.autonomy import assess
                decision = assess(
                    result,
                    provider_name=str(self.view.project.settings.get("llm", "")),
                    clip_count=len(self.view.timeline.clips))
                self._append(
                    f"Autonomy: {decision.confidence:.2f} confidence, "
                    + ("auto apply" if decision.auto else "review required"))
                if decision.reasons:
                    self._append("  " + "; ".join(decision.reasons))
                if decision.auto:
                    self.apply_result()
                else:
                    self.btn_apply.setEnabled(True)
                    self.status.setText("Review required")
            else:
                self.btn_apply.setEnabled(True)
        elif result.issues:
            self.btn_apply.setEnabled(bool(result.changes))
            self.btn_discard.setEnabled(bool(result.changes))

    def apply_result(self):
        if self._result is None or self._applied:
            return
        errors = [issue for issue in (self._result.issues or [])
                  if isinstance(issue, dict)
                  and issue.get("severity") == "error"]
        if errors:
            QMessageBox.warning(
                self, "Recap Copilot",
                "This plan has errors and cannot be applied:\n"
                + "\n".join(str(e.get("message", e)) for e in errors[:5]))
            return
        if not bool(self.mode.currentData()) and not getattr(
                self, "_review_confirmed", False):
            from core.agent.diff import diff_timelines
            rows = diff_timelines(self.view.timeline, self._result.timeline)
            dialog = QDialog(self)
            dialog.setWindowTitle("Review agent changes")
            dialog.resize(720, 420)
            layout = QVBoxLayout(dialog)
            title = QLabel(
                f"{len(rows)} change(s) across "
                f"{len(set(row.clip_id for row in rows))} clip(s)")
            title.setStyleSheet("font-size:14px; font-weight:700;")
            layout.addWidget(title)
            table = QTableWidget(len(rows[:200]), 5)
            table.setHorizontalHeaderLabels(
                ["Change", "Clip", "Field", "Before", "After"])
            table.verticalHeader().hide()
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.horizontalHeader().setStretchLastSection(True)
            for index, row in enumerate(rows[:200]):
                values = [row.kind, str(row.clip_id), row.field,
                          str(row.before)[:60], str(row.after)[:60]]
                for column, value in enumerate(values):
                    table.setItem(index, column, QTableWidgetItem(value))
            layout.addWidget(table, 1)
            buttons = QDialogButtonBox(
                QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            if dialog.exec() != QDialog.Accepted:
                return
            self._review_confirmed = True
        before = copy.deepcopy(self.view.timeline.clips)
        after = copy.deepcopy(self._result.timeline.clips)
        self.view.undo_stack.do(
            ReplaceTimeline(before, after, "Recap Copilot edit"),
            self.view.timeline)
        self.view._touch()
        self.view.canvas.set_timeline(self.view.timeline)
        for marker in self.view.timeline.markers:
            if marker.get("kind") == "export":
                self.view.project.settings.update(marker.get("settings", {}))
                self.view._touch()
        self.view.selected_id = None
        self.view.canvas.selected_id = None
        self.view.refresh_preview()
        self.view.lbl_status_msg.setText("Recap Copilot applied")
        self._applied = True
        self.btn_apply.setEnabled(False)
        self.btn_discard.setEnabled(False)
        self._record_feedback(True)
        self._append("\nApplied. Use Undo to revert this agent edit.")

    def discard_result(self):
        if self._result is None or self._applied:
            return
        self._record_feedback(False)
        self.btn_apply.setEnabled(False)
        self.btn_discard.setEnabled(False)
        self._append("\nDiscarded. The agent will avoid this pattern next time.")

    def _record_feedback(self, accepted: bool):
        run_id = getattr(self._result, "run_id", "")
        if not run_id:
            return
        from core.agent.learning import LearningStore
        from core.agent.skills import SkillLibrary
        store = LearningStore.load(self.view.project_path)
        try:
            store.record_feedback(run_id, accepted)
        except KeyError:
            return
        library = SkillLibrary.load(self.view.project_path)
        touched = library.record(
            getattr(self._result, "tools", []), accepted)
        from core.agent.preference_ranker import PreferenceRanker
        ranker = PreferenceRanker.load(self.view.project_path)
        ranker.learn(
            getattr(self._result, "candidate_scores", []),
            int(getattr(self._result, "chosen_candidate", 0)),
            accepted)
        from core.agent.profile import SeriesProfile
        profile = SeriesProfile.load(self.view.project_path)
        profile.record(
            accepted, style=getattr(self._result, "style", {}),
            tools=getattr(self._result, "tools", []),
            contributor="local")
        self._append(
            f"Learning saved: {'accepted' if accepted else 'rejected'}; "
            f"{len(touched)} skill(s) updated.")


class TeachSkillDialog(QDialog):
    """Create a reusable craft rule tied to real timeline tools."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from core.agent.tools import TOOL_NAMES
        self.tools = TOOL_NAMES
        self.setWindowTitle("Teach a skill")
        self.resize(560, 420)
        layout = QVBoxLayout(self)
        title = QLabel("Teach the editor a reusable rule")
        title.setStyleSheet("font-size:15px; font-weight:700;")
        layout.addWidget(title)
        hint = QLabel(
            "The rule is added to this project and used in every future agent plan.")
        hint.setStyleSheet(('color:' + PAINT["muted"] + ';'))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("comic-punch")
        form.addRow("Skill id", self.id_edit)
        self.category = QLineEdit("Custom")
        form.addRow("Category", self.category)
        self.tool_edit = QLineEdit()
        self.tool_edit.setPlaceholderText("set_keyframes, trim_clip")
        self.tool_edit.setToolTip("Tools: " + ", ".join(TOOL_NAMES))
        form.addRow("Tools", self.tool_edit)
        layout.addLayout(form)
        self.instruction = QPlainTextEdit()
        self.instruction.setPlaceholderText(
            "Punch in on the strongest panel line, then hold for one beat.")
        layout.addWidget(self.instruction, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.skill = None

    def _save(self):
        from core.agent.skills import SkillLibrary
        skill_id = self.id_edit.text().strip()
        instruction = self.instruction.toPlainText().strip()
        tools = [part.strip() for part in self.tool_edit.text().split(",")
                 if part.strip()]
        unknown = [tool for tool in tools if tool not in self.tools]
        if unknown:
            QMessageBox.warning(
                self, "Unknown tool",
                "Unknown timeline tool(s): " + ", ".join(unknown))
            return
        if not skill_id or not instruction or not tools:
            QMessageBox.warning(
                self, "Missing skill detail",
                "Enter an id, an instruction and at least one timeline tool.")
            return
        self.skill = (skill_id, instruction, tools,
                      self.category.text().strip() or "Custom")
        self.accept()


class SkillTrainerDialog(QDialog):
    """Inspect learned weights and add custom craft rules."""

    def __init__(self, view, parent=None):
        super().__init__(parent or view)
        self.view = view
        self.setWindowTitle("Editor skills")
        self.resize(860, 560)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            ('QTableWidget { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; gridline-color:' + PAINT["raised"] + '; }') +
            ('QHeaderView::section { background:' + PAINT["card"] + '; color:' + PAINT["muted"] + ';') +
            " border:none; padding:6px; }" +
            ('QPushButton { background:' + PAINT["raised"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["clip_video"] + '; border-radius:6px; padding:7px 12px; }') +
            ('QPushButton:hover { border-color:' + PAINT["accent"] + '; }') +
            ('QPushButton#agentPrimary { background:' + PAINT["accent"] + '; color:' + PAINT["paper"] + ';') +
            " border:none; font-weight:600; }")
        layout = QVBoxLayout(self)
        title = QLabel("Professional editing skills")
        title.setStyleSheet("font-size:17px; font-weight:700;")
        layout.addWidget(title)
        hint = QLabel(
            "Weights move when you Apply or Discard an agent plan. "
            "Higher weight means the planner receives that rule earlier.")
        hint.setStyleSheet(('color:' + PAINT["muted"] + ';'))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Skill", "Category", "Weight", "Accepted / rejected"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        for column in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeToContents)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.btn_teach = QPushButton("Teach skill...")
        self.btn_teach.setObjectName("agentPrimary")
        self.btn_teach.clicked.connect(self.teach)
        row.addWidget(self.btn_teach)
        self.btn_reset = QPushButton("Reset weights")
        self.btn_reset.clicked.connect(self.reset)
        row.addWidget(self.btn_reset)
        row.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        from core.agent.skills import SkillLibrary
        library = SkillLibrary.load(self.view.project_path)
        skills = sorted(
            library.all_skills(), key=lambda skill: -library.weight(skill.id))
        self.table.setRowCount(len(skills))
        for index, skill in enumerate(skills):
            weight = library.weight(skill.id)
            stat = library._stat(skill.id)
            values = [
                skill.instruction, skill.category, f"{weight:.2f}",
                f"{stat.get('accepted', 0)} / {stat.get('rejected', 0)}",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setToolTip(skill.instruction)
                self.table.setItem(index, column, item)

    def teach(self):
        from core.agent.skills import SkillLibrary
        dialog = TeachSkillDialog(self)
        if dialog.exec() != QDialog.Accepted or dialog.skill is None:
            return
        skill_id, instruction, tools, category = dialog.skill
        try:
            SkillLibrary.load(self.view.project_path).add_custom(
                skill_id, instruction, tools, category)
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Could not add skill", str(exc))
            return
        self.refresh()

    def reset(self):
        from core.agent.skills import SkillLibrary
        if QMessageBox.question(
                self, "Reset weights",
                "Reset every learned weight to 1.00? Custom skills are kept."
        ) != QMessageBox.Yes:
            return
        SkillLibrary.load(self.view.project_path).reset()
        self.refresh()


class SeriesMemoryDialog(QDialog):
    """Edit persistent series facts, episodes and spoiler terms."""

    def __init__(self, view, parent=None):
        super().__init__(parent or view)
        from core.agent.memory import SeriesMemory
        self.view = view
        self.memory = SeriesMemory.load(view.project_path, view.project)
        self.episodes = list(self.memory.data.get("episodes", []))
        self.setWindowTitle("Series memory")
        self.resize(760, 620)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            "QLineEdit, QPlainTextEdit, QListWidget {" +
            (' background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:6px 8px; }" +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:7px 14px; }" +
            ('QPushButton#memoryPrimary { background:' + PAINT["accent"] + ';') +
            " border:none; font-weight:600; }")
        layout = QVBoxLayout(self)
        title = QLabel("SERIES MEMORY")
        title.setStyleSheet("font-size:17px; font-weight:700;")
        layout.addWidget(title)
        hint = QLabel(
            "Blocked terms are merged into every agent run. "
            "Prior episodes give the planner continuity without future spoilers.")
        hint.setObjectName("agentHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        self.series = QLineEdit(str(self.memory.data.get("series", "")))
        form.addRow("Series", self.series)
        self.characters = QLineEdit(
            ", ".join(self.memory.data.get("characters", [])))
        form.addRow("Characters", self.characters)
        self.blocked = QLineEdit(
            ", ".join(self.memory.data.get("spoiler_terms", [])))
        self.blocked.setPlaceholderText("comma separated terms to block")
        form.addRow("Blocked terms", self.blocked)
        self.continuity = QPlainTextEdit(
            "\n".join(self.memory.data.get("continuity", [])))
        self.continuity.setMaximumHeight(90)
        form.addRow("Continuity", self.continuity)
        layout.addLayout(form)

        body = QHBoxLayout()
        self.episode_list = QListWidget()
        body.addWidget(self.episode_list, 1)
        edit = QVBoxLayout()
        self.episode_name = QLineEdit()
        self.episode_name.setPlaceholderText("Episode name")
        self.episode_summary = QPlainTextEdit()
        self.episode_summary.setPlaceholderText("What happened")
        self.episode_summary.setMaximumHeight(110)
        self.episode_spoilers = QLineEdit()
        self.episode_spoilers.setPlaceholderText(
            "Spoilers from this episode, comma separated")
        edit.addWidget(QLabel("Episode"))
        edit.addWidget(self.episode_name)
        edit.addWidget(self.episode_summary)
        edit.addWidget(self.episode_spoilers)
        add = QPushButton("Add / update")
        add.clicked.connect(self.add_episode)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_episode)
        edit.addWidget(add)
        edit.addWidget(remove)
        edit.addStretch()
        body.addLayout(edit, 1)
        layout.addLayout(body, 1)

        self.episode_list.currentRowChanged.connect(self._select_episode)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setObjectName("memoryPrimary")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh_episodes()

    def _refresh_episodes(self):
        self.episode_list.clear()
        for episode in self.episodes:
            self.episode_list.addItem(episode.get("name", "Episode"))

    def _select_episode(self, row):
        if 0 <= row < len(self.episodes):
            episode = self.episodes[row]
            self.episode_name.setText(episode.get("name", ""))
            self.episode_summary.setPlainText(episode.get("summary", ""))
            self.episode_spoilers.setText(
                ", ".join(episode.get("spoilers", [])))

    def add_episode(self):
        name = self.episode_name.text().strip()
        if not name:
            return
        episode = {
            "name": name,
            "summary": self.episode_summary.toPlainText().strip(),
            "spoilers": [item.strip() for item in
                         self.episode_spoilers.text().split(",")
                         if item.strip()],
        }
        for index, existing in enumerate(self.episodes):
            if existing.get("name") == name:
                self.episodes[index] = episode
                break
        else:
            self.episodes.append(episode)
        self._refresh_episodes()

    def remove_episode(self):
        row = self.episode_list.currentRow()
        if 0 <= row < len(self.episodes):
            self.episodes.pop(row)
            self._refresh_episodes()

    def save(self):
        self.memory.data["series"] = self.series.text().strip()
        self.memory.data["characters"] = [
            item.strip() for item in self.characters.text().split(",")
            if item.strip()]
        self.memory.data["spoiler_terms"] = [
            item.strip() for item in self.blocked.text().split(",")
            if item.strip()]
        self.memory.data["continuity"] = [
            line.strip() for line in
            self.continuity.toPlainText().splitlines() if line.strip()]
        self.memory.data["episodes"] = self.episodes
        self.memory.save()
        self.accept()


class SequenceSettingsDialog(QDialog):
    def __init__(self, name, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sequence Settings")
        self.resize(420, 300)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            "QLineEdit, QSpinBox, QComboBox, QDoubleSpinBox {" +
            (' background:' + PAINT["panel"] + '; color:' + PAINT["text"] + '; border:1px solid ' + PAINT["border_strong"] + ';') +
            " border-radius:5px; padding:4px 7px; }" +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 14px; }'))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(name)
        self.width = QSpinBox()
        self.width.setRange(320, 7680)
        self.width.setValue(int(settings.get("width", 1080)))
        self.height = QSpinBox()
        self.height.setRange(320, 7680)
        self.height.setValue(int(settings.get("height", 1920)))
        self.fps = QComboBox()
        for value in (24, 25, 30, 60):
            self.fps.addItem(f"{value} fps", value)
        index = self.fps.findData(int(settings.get("fps", 30)))
        self.fps.setCurrentIndex(max(0, index))
        self.crossfade = QDoubleSpinBox()
        self.crossfade.setRange(0.0, 5.0)
        self.crossfade.setSingleStep(0.1)
        self.crossfade.setSuffix(" s")
        self.crossfade.setValue(float(settings.get("crossfade", 0.0)))
        self.quality = QComboBox()
        self.quality.addItems([
            "Draft (Fast Preview)", "Standard (1080p)", "High (CRF 18)"])
        self.quality.setCurrentText(
            settings.get("quality_preset", "Standard (1080p)"))
        self.encoder = QComboBox()
        self.encoder.addItems([
            "libx264", "h264_nvenc", "h264_qsv", "h264_amf"])
        self.encoder.setCurrentText(settings.get("encoder", "libx264"))
        form.addRow("Sequence name", self.name)
        form.addRow("Width", self.width)
        form.addRow("Height", self.height)
        form.addRow("Frame rate", self.fps)
        form.addRow("Default crossfade", self.crossfade)
        form.addRow("Export quality", self.quality)
        form.addRow("Encoder", self.encoder)
        layout.addLayout(form)
        note = QLabel(
            "Output width, height, frame rate and crossfade are saved with "
            "this sequence. Switching sequences loads its own format.")
        note.setWordWrap(True)
        note.setStyleSheet(('color:' + PAINT["faint"] + '; font-size:11px;'))
        layout.addWidget(note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        return {
            "name": self.name.text().strip() or "Sequence",
            "width": self.width.value(),
            "height": self.height.value(),
            "fps": self.fps.currentData(),
            "crossfade": self.crossfade.value(),
            "quality_preset": self.quality.currentText(),
            "encoder": self.encoder.currentText(),
        }


class MulticamViewerDialog(QDialog):
    """Pick an angle from a thumbnail grid; the caller cuts at the playhead."""

    def __init__(self, paths, start, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Multicam Viewer")
        self.resize(720, 500)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["text"] + '; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }'))
        self.start = max(0.0, float(start))
        self.paths = list(paths)
        self.selected_index = -1
        self._workers = []
        self._streams = []
        self._playing = False
        self._labels = []
        layout = QVBoxLayout(self)
        title = QLabel("Choose an angle")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        grid = QGridLayout()
        for index, path in enumerate(self.paths):
            card = QFrame()
            card.setObjectName("panelCard")
            card_layout = QVBoxLayout(card)
            preview = QLabel("Loading...")
            preview.setAlignment(Qt.AlignCenter)
            preview.setMinimumSize(300, 150)
            preview.setStyleSheet(
                ('background:' + PAINT["ink"] + '; border:1px solid ' + PAINT["border"] + ';') +
                " border-radius:4px; color:#777;")
            button = QPushButton(f"Angle {index + 1}")
            button.clicked.connect(
                lambda checked=False, i=index: self._choose(i))
            card_layout.addWidget(preview)
            card_layout.addWidget(button)
            self._labels.append(preview)
            grid.addWidget(card, index // 2, index % 2)
            worker = FrameExtractor(path, start, self)
            worker.ready.connect(
                lambda frame_path, _seconds, label=preview:
                self._thumb_ready(label, frame_path))
            worker.finished.connect(worker.deleteLater)
            self._workers.append(worker)
            worker.start()
        layout.addLayout(grid)
        controls = QHBoxLayout()
        self.play_btn = QPushButton("Play Angles")
        self.play_btn.clicked.connect(self._toggle_playback)
        controls.addWidget(self.play_btn)
        controls.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self._close)
        controls.addWidget(close)
        layout.addLayout(controls)

    def _toggle_playback(self):
        if self._playing:
            self._stop_streams()
            return
        import shutil
        if not tool_path("ffmpeg"):
            return
        fps = 15
        for index, path in enumerate(self.paths):
            worker = PlaybackFrameStream(
                path, self.start, 10.0, fps, 320, 180, 1.0, False, self)
            worker.frameReady.connect(
                lambda image, _time, i=index: self._label_image(i, image))
            worker.start()
            self._streams.append(worker)
        self._playing = True
        self.play_btn.setText("Pause Angles")

    def _label_image(self, index, image):
        if 0 <= index < len(self._labels):
            self._labels[index].setPixmap(image.scaled(
                self._labels[index].size(), Qt.KeepAspectRatio,
                Qt.SmoothTransformation))

    def _stop_streams(self):
        for worker in self._streams:
            worker.stop()
            worker.wait(500)
        self._streams = []
        self._playing = False
        self.play_btn.setText("Play Angles")

    def _close(self):
        self._stop_streams()
        self.reject()

    def _thumb_ready(self, label, path):
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            label.setPixmap(pixmap.scaled(
                label.size(), Qt.KeepAspectRatio,
                Qt.SmoothTransformation))

    def _choose(self, index):
        self._stop_streams()
        self.selected_index = index
        self.accept()

    def closeEvent(self, event):
        self._stop_streams()
        for worker in self._workers:
            if worker.isRunning():
                worker.wait(500)
        super().closeEvent(event)


class SourceMonitorDialog(QDialog):
    """Scrub a source and choose insert or overwrite at the playhead."""

    def __init__(self, path, project_settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Source Monitor")
        self.resize(760, 620)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["text"] + '; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }') +
            ('QPushButton#assemblePrimary { background:' + PAINT["accent"] + ';') +
            (' border:none; color:' + PAINT["paper"] + '; }') +
            ('QSlider::groove:horizontal { height:4px; background:' + PAINT["border"] + ';') +
            " border-radius:2px; }"
            "QSlider::handle:horizontal { width:12px; margin:-5px 0;" +
            (' background:' + PAINT["accent_text"] + '; border-radius:6px; }'))
        self.path = path
        self.mode = "insert"
        try:
            self.duration = max(
                0.1, float(probe(path).get("duration", 0.0) or 0.0))
        except Exception:
            self.duration = 5.0
        self._frame_timer = QTimer(self)
        self._frame_timer.setSingleShot(True)
        self._frame_timer.setInterval(120)
        self._frame_timer.timeout.connect(self._request_frame)
        self._generation = 0
        self._worker = None
        self._temp_frame = None
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        name = QLabel(os.path.basename(path))
        name.setStyleSheet(('font-size:14px; font-weight:700; color:' + PAINT["text"] + ';'))
        header.addWidget(name)
        header.addStretch()
        header.addWidget(QLabel(
            f"{int(project_settings.get('width', 1080))} x "
            f"{int(project_settings.get('height', 1920))}"))
        layout.addLayout(header)
        self.preview = QLabel("Loading source...")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(360)
        self.preview.setStyleSheet(
            ('background:' + PAINT["ink"] + '; color:#888; border:1px solid ' + PAINT["border"] + ';') +
            " border-radius:4px;")
        layout.addWidget(self.preview, 1)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, int(self.duration * 1000))
        self.in_point = 0.0
        self.out_point = self.duration
        self.slider.valueChanged.connect(self._scrub)
        layout.addWidget(self.slider)
        mark_row = QHBoxLayout()
        self.in_label = QLabel("In 00:00:00:00")
        self.out_label = QLabel("Out " + self._timecode(self.duration))
        mark_in = QPushButton("Mark In")
        mark_in.clicked.connect(self._mark_in)
        mark_out = QPushButton("Mark Out")
        mark_out.clicked.connect(self._mark_out)
        mark_row.addWidget(self.in_label)
        mark_row.addWidget(self.out_label)
        mark_row.addStretch()
        mark_row.addWidget(mark_in)
        mark_row.addWidget(mark_out)
        layout.addLayout(mark_row)
        QShortcut(QKeySequence("I"), self,
                  context=Qt.WidgetWithChildrenShortcut,
                  activated=self._mark_in)
        QShortcut(QKeySequence("O"), self,
                  context=Qt.WidgetWithChildrenShortcut,
                  activated=self._mark_out)
        self.time_label = QLabel("00:00:00:00")
        self.time_label.setAlignment(Qt.AlignRight)
        self.time_label.setStyleSheet(
            ('font-family:Consolas,monospace; color:' + PAINT["text"] + ';'))
        layout.addWidget(self.time_label)
        buttons = QHBoxLayout()
        buttons.addStretch()
        insert = QPushButton("Insert at Playhead")
        insert.setObjectName("assemblePrimary")
        insert.clicked.connect(lambda: self._finish("insert"))
        overwrite = QPushButton("Overwrite at Playhead")
        overwrite.clicked.connect(lambda: self._finish("overwrite"))
        cancel = QPushButton("Close")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(insert)
        buttons.addWidget(overwrite)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        suffix = os.path.splitext(path)[1].lower()
        if suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                self.preview.setPixmap(pixmap.scaled(
                    self.preview.size(), Qt.KeepAspectRatio,
                    Qt.SmoothTransformation))
        else:
            QTimer.singleShot(0, self._request_frame)

    def _scrub(self, value):
        self.time_label.setText(self._timecode(value / 1000.0))
        self._frame_timer.start()

    def _mark_in(self):
        self.in_point = min(self.slider.value() / 1000.0,
                            self.out_point - 0.1)
        self.in_label.setText(f"In {self._timecode(self.in_point)}")

    def _mark_out(self):
        self.out_point = max(self.slider.value() / 1000.0,
                             self.in_point + 0.1)
        self.out_label.setText(f"Out {self._timecode(self.out_point)}")

    def _timecode(self, seconds):
        fps = 30
        frames = int(round(seconds * fps))
        return (f"{frames // (fps * 3600):02d}:"
                f"{(frames // (fps * 60)) % 60:02d}:"
                f"{(frames // fps) % 60:02d}:{frames % fps:02d}")

    def _request_frame(self):
        self._generation += 1
        generation = self._generation
        worker = FrameExtractor(
            self.path, self.slider.value() / 1000.0, self)
        worker.ready.connect(
            lambda frame_path, _seconds, gen=generation:
            self._frame_ready(frame_path, gen))
        worker.failed.connect(
            lambda message, gen=generation:
            self._frame_failed(message, gen))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _frame_ready(self, frame_path, generation):
        if generation != self._generation:
            return
        pixmap = QPixmap(frame_path)
        if not pixmap.isNull():
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(), Qt.KeepAspectRatio,
                Qt.SmoothTransformation))
        if (frame_path != self.path and self._temp_frame
                and self._temp_frame != frame_path):
            try:
                os.remove(self._temp_frame)
            except OSError:
                pass
        if frame_path != self.path:
            self._temp_frame = frame_path

    def _frame_failed(self, message, generation):
        if generation == self._generation:
            self.preview.setText(f"Source preview unavailable\n{message}")

    def _finish(self, mode):
        self.mode = mode
        self.accept()

    def closeEvent(self, event):
        if self._worker is not None:
            self._worker.requestInterruption()
            self._worker.wait(500)
        if self._temp_frame:
            try:
                os.remove(self._temp_frame)
            except OSError:
                pass
        super().closeEvent(event)


class ExportDialog(QDialog):
    RESOLUTIONS = {
        "Vertical 1080 -- 1920": (1080, 1920),
        "Vertical 720 -- 1280": (720, 1280),
        "Landscape 1920 -- 1080": (1920, 1080),
        "Landscape 1280 -- 720": (1280, 720),
    }

    def __init__(self, settings, default_output, parent=None, presets=None,
                 duration=0.0):
        super().__init__(parent)
        self.setWindowTitle("Export video")
        self.resize(460, 430)
        self.presets = dict(presets or {})
        self._duration = max(0.0, float(duration or 0.0))
        self.deleted_presets = set()
        self._applying_preset = False
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLineEdit, QComboBox, QSpinBox { background:' + PAINT["panel"] + ';') +
            (' color:' + PAINT["text"] + '; border:1px solid ' + PAINT["border_strong"] + ';') +
            " border-radius:5px; padding:5px 8px; }" +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:7px 14px; }" +
            ('QPushButton#exportPrimary { background:' + PAINT["accent"] + ';') +
            " border:none; font-weight:600; }")
        form = QFormLayout(self)
        self.output = QLineEdit(default_output)
        browse_row = QHBoxLayout()
        browse_row.addWidget(self.output, 1)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        browse_row.addWidget(browse)
        form.addRow("Output", browse_row)
        preset_row = QHBoxLayout()
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Custom", "")
        for name in self.presets:
            self.preset_combo.addItem(name, name)
        self.preset_combo.currentIndexChanged.connect(self._apply_preset)
        save_preset = QPushButton("Save...")
        save_preset.clicked.connect(self._save_preset)
        delete_preset = QPushButton("Delete")
        delete_preset.clicked.connect(self._delete_preset)
        preset_row.addWidget(self.preset_combo, 1)
        preset_row.addWidget(save_preset)
        preset_row.addWidget(delete_preset)
        form.addRow("Preset", preset_row)
        preset_io = QHBoxLayout()
        import_preset = QPushButton("Import JSON...")
        import_preset.clicked.connect(self._import_presets)
        export_preset = QPushButton("Export JSON...")
        export_preset.clicked.connect(self._export_presets)
        preset_io.addWidget(import_preset)
        preset_io.addWidget(export_preset)
        preset_io.addStretch()
        form.addRow("Library", preset_io)
        self.range_start = QDoubleSpinBox()
        self.range_start.setRange(0.0, max(0.1, self._duration))
        self.range_start.setDecimals(2)
        self.range_start.setSuffix(" s")
        self.range_end = QDoubleSpinBox()
        self.range_end.setRange(0.1, max(0.1, self._duration))
        self.range_end.setDecimals(2)
        self.range_end.setSuffix(" s")
        self.range_end.setValue(max(0.1, self._duration))
        range_row = QHBoxLayout()
        range_row.addWidget(QLabel("From"))
        range_row.addWidget(self.range_start, 1)
        range_row.addWidget(QLabel("To"))
        range_row.addWidget(self.range_end, 1)
        form.addRow("Range", range_row)
        self.range_start.valueChanged.connect(self._range_changed)
        self.range_end.valueChanged.connect(self._range_changed)
        self.captions = QCheckBox("Burn captions")
        self.captions.setChecked(True)
        form.addRow("Captions", self.captions)
        width = int(settings.get("width", 1080))
        height = int(settings.get("height", 1920))
        self._project_size = (width, height)
        self.resolution = QComboBox()
        self.resolution.addItem(f"Project ({width} -- {height})")
        self.resolution.addItems(list(self.RESOLUTIONS))
        for index, (_, size) in enumerate(self.RESOLUTIONS.items(), 1):
            if size == (width, height):
                self.resolution.setCurrentIndex(index)
                break
        form.addRow("Resolution", self.resolution)
        self.fps = QSpinBox()
        self.fps.setRange(15, 60)
        self.fps.setValue(int(settings.get("fps", 30) or 30))
        form.addRow("Frame rate", self.fps)
        self.color_space = QComboBox()
        for label, value in (
                ("Rec.709 (SDR)", ("bt709", "bt709", "bt709")),
                ("sRGB (full range)", ("bt709", "bt709", "bt709")),
                ("HDR10 (BT.2020 PQ)",
                 ("bt2020", "smpte2084", "bt2020nc"))):
            self.color_space.addItem(label, value)
        form.addRow("Color space", self.color_space)
        self.hdr = QCheckBox("HDR10 (HEVC 10-bit)")
        self.hdr.setToolTip(
            "Export 10-bit HEVC with BT.2020/PQ tags. Use only for HDR sources.")
        self.hdr.toggled.connect(self._hdr_toggled)
        form.addRow("HDR", self.hdr)
        self.color_range = QComboBox()
        self.color_range.addItem("Limited (video)", "tv")
        self.color_range.addItem("Full (PC)", "pc")
        form.addRow("Color range", self.color_range)
        self.quality = QComboBox()
        self.quality.addItems(["Draft", "Standard", "High"])
        preset = settings.get("quality_preset", "Standard")
        self.quality.setCurrentText(
            preset if preset in ("Draft", "Standard", "High") else "Standard")
        form.addRow("Quality", self.quality)
        self.crf = QSpinBox()
        self.crf.setRange(0, 51)
        self.crf.setSpecialValueText("Auto")
        self.crf.setValue(int(settings.get("crf", 0) or 0))
        self.crf.setToolTip(
            "0 uses the quality preset. Lower values are higher quality; "
            "18-28 is typical for H.264.")
        form.addRow("CRF (0 = auto)", self.crf)
        self.video_bitrate = QComboBox()
        for label, value in (
                ("Auto (CRF)", ""), ("4 Mbps", "4M"),
                ("8 Mbps", "8M"), ("12 Mbps", "12M"),
                ("20 Mbps", "20M"), ("35 Mbps", "35M")):
            self.video_bitrate.addItem(label, value)
        current_bitrate = str(settings.get("video_bitrate", "") or "")
        index = self.video_bitrate.findData(current_bitrate)
        if index >= 0:
            self.video_bitrate.setCurrentIndex(index)
        self.video_bitrate.setToolTip(
            "Target bitrate for delivery. Auto uses CRF quality.")
        form.addRow("Video bitrate", self.video_bitrate)
        self.audio_codec = QComboBox()
        for label, value in (("AAC", "aac"), ("MP3", "libmp3lame")):
            self.audio_codec.addItem(label, value)
        codec_index = self.audio_codec.findData(
            str(settings.get("audio_codec", "aac")))
        if codec_index >= 0:
            self.audio_codec.setCurrentIndex(codec_index)
        form.addRow("Audio codec", self.audio_codec)
        self.audio_bitrate = QComboBox()
        for label, value in (
                ("128 kbps", "128k"), ("192 kbps", "192k"),
                ("256 kbps", "256k"), ("320 kbps", "320k")):
            self.audio_bitrate.addItem(label, value)
        current_audio = str(settings.get("audio_bitrate", "192k"))
        audio_index = self.audio_bitrate.findData(current_audio)
        if audio_index >= 0:
            self.audio_bitrate.setCurrentIndex(audio_index)
        form.addRow("Audio bitrate", self.audio_bitrate)
        self.audio_sample_rate = QComboBox()
        for label, value in (("44.1 kHz", 44100), ("48 kHz", 48000)):
            self.audio_sample_rate.addItem(label, value)
        rate_index = self.audio_sample_rate.findData(
            int(settings.get("audio_sample_rate", 48000) or 48000))
        if rate_index >= 0:
            self.audio_sample_rate.setCurrentIndex(rate_index)
        form.addRow("Sample rate", self.audio_sample_rate)
        self.audio_channels = QComboBox()
        for label, value in (("Stereo", 2), ("Mono", 1)):
            self.audio_channels.addItem(label, value)
        channel_index = self.audio_channels.findData(
            int(settings.get("audio_channels", 2) or 2))
        if channel_index >= 0:
            self.audio_channels.setCurrentIndex(channel_index)
        form.addRow("Channels", self.audio_channels)
        self.encoder = QComboBox()
        self.encoder.addItem("CPU (H.264)", "libx264")
        self.encoder.addItem("NVIDIA NVENC", "h264_nvenc")
        self.encoder.addItem("Intel Quick Sync", "h264_qsv")
        self.encoder.addItem("AMD AMF", "h264_amf")
        current_encoder = settings.get("encoder", "libx264")
        index = self.encoder.findData(current_encoder)
        if index >= 0:
            self.encoder.setCurrentIndex(index)
        form.addRow("Encoder", self.encoder)
        self.normalize = QCheckBox(
            "Dynamic loudness normalization")
        self.normalize.setChecked(
            bool(settings.get("normalize_loudness", False)))
        form.addRow("Audio", self.normalize)
        note = QLabel("H.264 MP4 -- AAC -- timeline duration")
        note.setStyleSheet(('color:' + PAINT["faint"] + ';'))
        form.addRow("Format", note)
        self.estimate = QLabel("Estimated size: -")
        self.estimate.setStyleSheet(('color:' + PAINT["muted"] + ';'))
        self.estimate.setToolTip(
            "Rough estimate from resolution, frame rate and quality. "
            "Actual size depends on the source content.")
        form.addRow("Estimate", self.estimate)
        for widget, signal in (
                (self.resolution, self.resolution.currentIndexChanged),
                (self.quality, self.quality.currentIndexChanged),
                (self.fps, self.fps.valueChanged),
                (self.video_bitrate, self.video_bitrate.currentIndexChanged),
                (self.crf, self.crf.valueChanged)):
            signal.connect(self._update_estimate)
        self._update_estimate()
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = buttons.button(QDialogButtonBox.Ok)
        ok.setText("Export")
        ok.setObjectName("exportPrimary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _hdr_toggled(self, enabled):
        target = ("bt2020", "smpte2084", "bt2020nc") if enabled else (
            "bt709", "bt709", "bt709")
        index = self.color_space.findData(target)
        if index >= 0:
            self.color_space.setCurrentIndex(index)

    def _range_changed(self):
        if self.range_end.value() <= self.range_start.value():
            self.range_end.setValue(
                min(self.range_end.maximum(),
                    self.range_start.value() + 0.5))
        self._update_estimate()

    def _update_estimate(self):
        length = max(0.0, self.range_end.value() - self.range_start.value())
        if length <= 0:
            self.estimate.setText("Estimated size: -")
            return
        values = self.values()
        width, height = int(values["width"]), int(values["height"])
        fps = int(values["fps"])
        quality = values["quality_preset"]
        bitrate = str(values.get("video_bitrate", "") or "")
        if bitrate.endswith("M"):
            size_mb = length * float(bitrate[:-1]) / 8.0
        else:
            bits_per_pixel = {"Draft": 0.05, "Standard": 0.09,
                              "High": 0.14}.get(quality, 0.09)
            crf = int(values.get("crf", 0) or 0)
            if crf:
                bits_per_pixel *= 2 ** ((28 - crf) / 6.0)
            bits_per_pixel = max(0.015, min(0.40, bits_per_pixel))
            size_mb = (length * width * height * fps
                       * bits_per_pixel / 8.0) / (1024 * 1024)
        self.estimate.setText(f"Estimated size: ~{size_mb:.0f} MB")

    def _apply_preset(self, _index=None):
        if self._applying_preset:
            return
        name = self.preset_combo.currentData()
        if not name or name not in self.presets:
            return
        values = self.presets[name]
        self._applying_preset = True
        try:
            target = (int(values.get("width", 1080)),
                      int(values.get("height", 1920)))
            self.resolution.setCurrentIndex(0)
            for index, (_, size) in enumerate(
                    self.RESOLUTIONS.items(), 1):
                if size == target:
                    self.resolution.setCurrentIndex(index)
                    break
            self.fps.setValue(int(values.get("fps", 30)))
            space = (str(values.get("color_primaries", "bt709")),
                     str(values.get("color_trc", "bt709")),
                     str(values.get("colorspace", "bt709")))
            hdr = bool(values.get("hdr", False))
            self.hdr.setChecked(hdr)
            space_index = self.color_space.findData(space)
            if space_index >= 0:
                self.color_space.setCurrentIndex(space_index)
            range_index = self.color_range.findData(
                str(values.get("color_range", "tv")))
            if range_index >= 0:
                self.color_range.setCurrentIndex(range_index)
            quality = values.get("quality_preset", "Standard")
            if quality in ("Draft", "Standard", "High"):
                self.quality.setCurrentText(quality)
            self.crf.setValue(int(values.get("crf", 0) or 0))
            bitrate = str(values.get("video_bitrate", "") or "")
            bitrate_index = self.video_bitrate.findData(bitrate)
            if bitrate_index >= 0:
                self.video_bitrate.setCurrentIndex(bitrate_index)
            audio_bitrate = str(values.get("audio_bitrate", "192k"))
            audio_index = self.audio_bitrate.findData(audio_bitrate)
            if audio_index >= 0:
                self.audio_bitrate.setCurrentIndex(audio_index)
            codec_index = self.audio_codec.findData(
                str(values.get("audio_codec", "aac")))
            if codec_index >= 0:
                self.audio_codec.setCurrentIndex(codec_index)
            rate_index = self.audio_sample_rate.findData(
                int(values.get("audio_sample_rate", 48000) or 48000))
            if rate_index >= 0:
                self.audio_sample_rate.setCurrentIndex(rate_index)
            channel_index = self.audio_channels.findData(
                int(values.get("audio_channels", 2) or 2))
            if channel_index >= 0:
                self.audio_channels.setCurrentIndex(channel_index)
            encoder = values.get("encoder", "libx264")
            encoder_index = self.encoder.findData(encoder)
            if encoder_index >= 0:
                self.encoder.setCurrentIndex(encoder_index)
            self.normalize.setChecked(
                bool(values.get("normalize_loudness", False)))
        finally:
            self._applying_preset = False

    def _save_preset(self):
        name, ok = QInputDialog.getText(
            self, "Save export preset", "Preset name:")
        name = name.strip()
        if not ok or not name:
            return
        self.presets[name] = self.values()
        self.deleted_presets.discard(name)
        self._applying_preset = True
        try:
            index = self.preset_combo.findData(name)
            if index < 0:
                self.preset_combo.addItem(name, name)
                index = self.preset_combo.count() - 1
            self.preset_combo.setCurrentIndex(index)
        finally:
            self._applying_preset = False

    def _import_presets(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import presets", "", "JSON (*.json)")
        if not path:
            return
        try:
            from core.editor.presets import load_presets
            incoming = load_presets(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Import presets", str(exc))
            return
        self.presets.update(incoming)
        self.deleted_presets.difference_update(incoming)
        current = self.preset_combo.currentData()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItem("Custom", "")
        for name in self.presets:
            self.preset_combo.addItem(name, name)
        index = self.preset_combo.findData(current)
        self.preset_combo.setCurrentIndex(max(0, index))
        self.preset_combo.blockSignals(False)

    def _export_presets(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export presets", "export_presets.json", "JSON (*.json)")
        if not path:
            return
        try:
            from core.editor.presets import save_presets
            save_presets(path, self.presets)
        except OSError as exc:
            QMessageBox.warning(self, "Export presets", str(exc))

    def _delete_preset(self):
        name = self.preset_combo.currentData()
        if not name or name not in self.presets:
            return
        self.presets.pop(name, None)
        self.deleted_presets.add(name)
        index = self.preset_combo.findData(name)
        if index >= 0:
            self.preset_combo.removeItem(index)

    def _browse(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save export", self.output.text(), "MP4 (*.mp4)")
        if path:
            self.output.setText(path)

    def output_path(self):
        path = self.output.text().strip()
        if path and not path.lower().endswith(".mp4"):
            path += ".mp4"
        return path

    def values(self):
        text = self.resolution.currentText()
        if text.startswith("Project"):
            width, height = self._project_size
        else:
            width, height = self.RESOLUTIONS[text]
        result = {
            "width": width,
            "height": height,
            "fps": self.fps.value(),
            "color_primaries": self.color_space.currentData()[0],
            "color_trc": self.color_space.currentData()[1],
            "colorspace": self.color_space.currentData()[2],
            "color_range": self.color_range.currentData() or "tv",
            "hdr": self.hdr.isChecked(),
            "pix_fmt": "yuv420p10le" if self.hdr.isChecked() else "yuv420p",
            "quality_preset": self.quality.currentText(),
            "encoder": self.encoder.currentData(),
            "video_bitrate": self.video_bitrate.currentData() or "",
            "audio_codec": self.audio_codec.currentData() or "aac",
            "audio_bitrate": self.audio_bitrate.currentData() or "192k",
            "audio_sample_rate": self.audio_sample_rate.currentData() or 48000,
            "audio_channels": self.audio_channels.currentData() or 2,
            "normalize_loudness": self.normalize.isChecked(),
            "range_start": self.range_start.value(),
            "range_end": self.range_end.value(),
            "include_captions": self.captions.isChecked(),
        }
        if self.crf.value() > 0:
            result["crf"] = self.crf.value()
        return result


class PresetConflictDialog(QDialog):
    """Resolve same-name presets arriving from the sync folder."""

    def __init__(self, conflicts, current, incoming, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preset Conflicts")
        self.resize(600, 380)
        self.current = dict(current)
        self.incoming = dict(incoming)
        self.modes = {}
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            ('QComboBox { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:5px; padding:4px; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }'))
        layout = QVBoxLayout(self)
        title = QLabel("SYNCED PRESET CONFLICTS")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel(
            "The sync folder contains presets with the same names but "
            "different settings."))
        grid = QGridLayout()
        grid.addWidget(QLabel("Preset"), 0, 0)
        grid.addWidget(QLabel("Resolution"), 0, 1)
        for row, (name, _local) in enumerate(conflicts, 1):
            grid.addWidget(QLabel(name), row, 0)
            combo = QComboBox()
            combo.addItem("Keep both (remote + local copy)", "both")
            combo.addItem("Remote wins", "remote")
            combo.addItem("Local wins", "local")
            combo.currentIndexChanged.connect(
                lambda _index, n=name, c=combo: self._set_mode(n, c))
            grid.addWidget(combo, row, 1)
            self.modes[name] = "both"
        layout.addLayout(grid)
        layout.addStretch()
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_mode(self, name, combo):
        self.modes[name] = combo.currentData()

    def merged(self):
        from core.editor.presets import resolve_conflicts
        return resolve_conflicts(self.current, self.incoming, self.modes)


class ExportPresetLibraryDialog(QDialog):
    """Manage named export presets for the active sequence."""

    def __init__(self, presets, parent=None, sync_dir=""):
        super().__init__(parent)
        self.setWindowTitle("Export Preset Library")
        self.resize(620, 450)
        self.sync_dir = sync_dir or ""
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            ('QListWidget { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:5px; padding:3px; }') +
            "QListWidget::item { padding:6px; }" +
            ('QListWidget::item:selected { background:' + PAINT["clip_video"] + '; color:#fff; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }'))
        self.presets = copy.deepcopy(presets or {})
        self.deleted = set()
        self._pruned_backup = {}
        layout = QVBoxLayout(self)
        title = QLabel("EXPORT PRESETS")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.list = QListWidget()
        self.list.currentTextChanged.connect(self._show_details)
        layout.addWidget(self.list, 1)
        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setObjectName("mutedLabel11")
        layout.addWidget(self.details)
        row = QHBoxLayout()
        rename = QPushButton("Rename...")
        rename.clicked.connect(self._rename)
        remove = QPushButton("Delete")
        remove.clicked.connect(self._delete)
        import_btn = QPushButton("Import JSON...")
        import_btn.clicked.connect(self._import)
        export_btn = QPushButton("Export JSON...")
        export_btn.clicked.connect(self._export)
        sync_btn = QPushButton("Sync Folder...")
        sync_btn.clicked.connect(self._choose_sync)
        prune_btn = QPushButton("Prune Conflicts")
        prune_btn.clicked.connect(self._prune_conflicts)
        self.undo_prune_btn = QPushButton("Undo Prune")
        self.undo_prune_btn.setEnabled(False)
        self.undo_prune_btn.clicked.connect(self._undo_prune)
        row.addWidget(rename)
        row.addWidget(remove)
        row.addWidget(import_btn)
        row.addWidget(export_btn)
        row.addWidget(sync_btn)
        row.addWidget(prune_btn)
        row.addWidget(self.undo_prune_btn)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh()

    def _refresh(self):
        current = self.list.currentItem().text() if self.list.currentItem() else ""
        self.list.clear()
        self.list.addItems(sorted(self.presets))
        for index in range(self.list.count()):
            if self.list.item(index).text() == current:
                self.list.setCurrentRow(index)
                break
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        current = self.list.currentItem()
        self._show_details(current.text() if current else "")

    def _show_details(self, name):
        if name not in self.presets:
            self.details.setText("")
            return
        values = self.presets[name]
        self.details.setText(
            f"{values.get('width', '?')} x {values.get('height', '?')} | "
            f"{values.get('fps', '?')} fps | "
            f"{values.get('quality_preset', '?')} | "
            f"{values.get('encoder', '?')}")

    def _rename(self):
        item = self.list.currentItem()
        if item is None:
            return
        name, ok = QInputDialog.getText(
            self, "Rename preset", "Name:", text=item.text())
        name = name.strip()
        if not ok or not name or name == item.text():
            return
        old = item.text()
        self.deleted.add(old)
        self.deleted.discard(name)
        self.presets[name] = self.presets.pop(old)
        self._refresh()

    def _delete(self):
        item = self.list.currentItem()
        if item is None:
            return
        self.deleted.add(item.text())
        self.presets.pop(item.text(), None)
        self._refresh()

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import presets", "", "JSON (*.json)")
        if not path:
            return
        try:
            from core.editor.presets import load_presets
            incoming = load_presets(path)
            self.presets.update(incoming)
            self.deleted.difference_update(incoming)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Import presets", str(exc))
            return
        self._refresh()

    def _prune_conflicts(self):
        from core.editor.presets import prune_conflicts
        clean, removed = prune_conflicts(self.presets)
        if not removed:
            self.details.setText("No conflict copies found.")
            return
        answer = QMessageBox.question(
            self, "Prune conflicts",
            f"Remove {len(removed)} conflict copy(ies)?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self._pruned_backup = {
            name: self.presets[name] for name in removed}
        self.presets = clean
        self._refresh()
        self.undo_prune_btn.setEnabled(True)
        self.details.setText(
            f"Removed {len(removed)} conflict copy(ies).")

    def _undo_prune(self):
        if not self._pruned_backup:
            return
        self.presets.update(self._pruned_backup)
        count = len(self._pruned_backup)
        self._pruned_backup = {}
        self._refresh()
        self.undo_prune_btn.setEnabled(False)
        self.details.setText(f"Restored {count} conflict copy(ies).")

    def _choose_sync(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose a synced preset folder", self.sync_dir)
        if folder:
            self.sync_dir = folder
            self.setWindowTitle(
                f"Export Preset Library - sync: {folder}")

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export presets", "export_presets.json", "JSON (*.json)")
        if not path:
            return
        try:
            from core.editor.presets import save_presets
            save_presets(path, self.presets)
        except OSError as exc:
            QMessageBox.warning(self, "Export presets", str(exc))

    def values(self):
        return self.presets

    def deleted_values(self):
        return set(self.deleted)


class BatchExportDialog(QDialog):
    """Queue several resolution exports in one background batch."""

    PRESETS = (
        ("Vertical 1080 -- 1920", 1080, 1920, "vertical_1080"),
        ("Vertical 720 -- 1280", 720, 1280, "vertical_720"),
        ("Landscape 1920 -- 1080", 1920, 1080, "landscape_1080"),
        ("Landscape 1280 -- 720", 1280, 720, "landscape_720"),
    )

    def __init__(self, settings, default_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Batch export")
        self.resize(440, 330)
        self.settings = dict(settings)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Output folder"))
        row = QHBoxLayout()
        self.folder = QLineEdit(default_dir)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        layout.addWidget(QLabel("Resolutions"))
        self.checks = {}
        current = (int(settings.get("width", 1080)),
                   int(settings.get("height", 1920)))
        for label, width, height, suffix in self.PRESETS:
            check = QCheckBox(label)
            check.setChecked((width, height) == current)
            self.checks[suffix] = (check, width, height)
            layout.addWidget(check)
        note = QLabel(
            "Jobs render sequentially. Pause, cancel and clip cache apply "
            "to each job.")
        note.setWordWrap(True)
        note.setStyleSheet(('color:' + PAINT["faint"] + '; font-size:11px;'))
        layout.addWidget(note)
        retry_row = QHBoxLayout()
        retry_row.addWidget(QLabel("Retries per job"))
        self.retries = QSpinBox()
        self.retries.setRange(0, 3)
        self.retries.setValue(0)
        retry_row.addWidget(self.retries)
        retry_row.addStretch()
        layout.addLayout(retry_row)
        self.continue_check = QCheckBox(
            "Continue with remaining jobs if one fails")
        layout.addWidget(self.continue_check)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Start batch")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self):
        path = QFileDialog.getExistingDirectory(
            self, "Batch output folder", self.folder.text())
        if path:
            self.folder.setText(path)

    def retry_count(self):
        return int(self.retries.value())

    def continue_on_failure(self):
        return bool(self.continue_check.isChecked())

    def jobs(self):
        folder = self.folder.text().strip()
        jobs = []
        for suffix, (check, width, height) in self.checks.items():
            if not check.isChecked():
                continue
            settings = dict(self.settings)
            settings["width"] = width
            settings["height"] = height
            jobs.append((os.path.join(folder, f"export_{suffix}.mp4"),
                         settings))
        return jobs


class ReviewDialog(QDialog):
    def __init__(self, store, playhead, parent=None):
        super().__init__(parent)
        self.store = store
        self.playhead = float(playhead)
        self.setWindowTitle("Review comments")
        self.resize(640, 420)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Time", "Comment", "Author", "Resolved"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Comment at playhead")
        row.addWidget(self.input, 1)
        add = QPushButton("Add")
        add.clicked.connect(self._add)
        row.addWidget(add)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        resolve = buttons.addButton(
            "Resolve selected", QDialogButtonBox.ActionRole)
        resolve.clicked.connect(self._resolve)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        for row in self.store.comments():
            index = self.table.rowCount()
            self.table.insertRow(index)
            self.table.setItem(index, 0, QTableWidgetItem(
                f"{float(row.get('time', 0)):.2f}s"))
            item = QTableWidgetItem(str(row.get("text", "")))
            item.setData(Qt.UserRole, row.get("id", ""))
            self.table.setItem(index, 1, item)
            self.table.setItem(index, 2, QTableWidgetItem(
                str(row.get("author", ""))))
            self.table.setItem(index, 3, QTableWidgetItem(
                "yes" if row.get("resolved") else "no"))

    def _add(self):
        try:
            self.store.add_comment(self.playhead, self.input.text())
        except ValueError:
            return
        self.input.clear()
        self.refresh()

    def _resolve(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        comment_id = str(self.table.item(
            rows[0].row(), 1).data(Qt.UserRole) or "")
        if comment_id:
            self.store.resolve(comment_id)
            self.refresh()


class RenderFarmDialog(QDialog):
    def __init__(self, coordinator, url, parent=None):
        super().__init__(parent)
        self.coordinator = coordinator
        self.setWindowTitle("Render farm")
        self.resize(780, 480)
        layout = QVBoxLayout(self)
        info = QLabel(f"Coordinator: {url}")
        info.setWordWrap(True)
        layout.addWidget(info)
        token_row = QHBoxLayout()
        token = QLabel(f"Worker token: {coordinator.token}")
        token.setTextInteractionFlags(Qt.TextSelectableByMouse)
        token_row.addWidget(token, 1)
        copy = QPushButton("Copy token")
        copy.clicked.connect(
            lambda: QApplication.clipboard().setText(coordinator.token))
        token_row.addWidget(copy)
        layout.addLayout(token_row)
        admin_row = QHBoxLayout()
        admin_label = QLabel(f"Admin token: {coordinator.admin_token}")
        admin_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        admin_row.addWidget(admin_label, 1)
        admin_copy = QPushButton("Copy admin token")
        admin_copy.clicked.connect(
            lambda: QApplication.clipboard().setText(
                coordinator.admin_token))
        admin_row.addWidget(admin_copy)
        layout.addLayout(admin_row)
        if coordinator.cert_path:
            from core.render.tls import fingerprint
            try:
                fp = fingerprint(coordinator.cert_path)
            except Exception:
                fp = ""
            fp_row = QHBoxLayout()
            fp_label = QLabel(f"TLS fingerprint: {fp}")
            fp_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            fp_label.setWordWrap(True)
            fp_row.addWidget(fp_label, 1)
            copy_fp = QPushButton("Copy fingerprint")
            copy_fp.clicked.connect(
                lambda: QApplication.clipboard().setText(fp))
            fp_row.addWidget(copy_fp)
            layout.addLayout(fp_row)
        hint = QLabel(
            "Start workers with tools/render_worker.py. Media paths must be "
            "visible to every worker (shared drive or UNC path)."
            + (f"\nTLS cert: {coordinator.cert_path}" if coordinator.cert_path
               else "\nTLS: off"))
        hint.setWordWrap(True)
        hint.setStyleSheet(('color:' + PAINT["muted"] + ';'))
        layout.addWidget(hint)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Job", "Output", "Status", "Error"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table, 1)
        self.summary = QLabel("")
        layout.addWidget(self.summary)
        export_row = QHBoxLayout()
        export = QPushButton("Export audit CSV...")
        export.clicked.connect(self.export_audit)
        export_row.addWidget(export)
        export_row.addStretch(1)
        layout.addLayout(export_row)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def export_audit(self):
        import csv
        path, _ = QFileDialog.getSaveFileName(
            self, "Export audit", "render_audit.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["time", "event", "job_id", "worker", "detail"])
            for row in self.coordinator.audit:
                writer.writerow([row.get("time", ""), row.get("event", ""),
                                 row.get("job_id", ""), row.get("worker", ""),
                                 row.get("detail", "")])
        self.summary.setText(f"Audit exported: {path}")

    def refresh(self):
        jobs = list(self.coordinator.jobs)
        self.table.setRowCount(0)
        for job in jobs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(job["id"][:8]))
            self.table.setItem(row, 1, QTableWidgetItem(job["output"]))
            self.table.setItem(row, 2, QTableWidgetItem(job["status"]))
            self.table.setItem(row, 3, QTableWidgetItem(job["error"]))
        counts = {}
        for job in jobs:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        self.summary.setText(
            f"{len(jobs)} job(s) · " + " · ".join(
                f"{key} {value}" for key, value in sorted(counts.items())))


class PluginManagerDialog(QDialog):
    wasmLoaded = Signal(str, str, object)

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self.registry = None
        self.setWindowTitle("Plugins")
        self.resize(760, 460)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Name", "Version", "Type", "Signed", "Permissions"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)
        self.status = QLabel("Choose a plugin and load it explicitly.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        load = buttons.addButton("Load selected", QDialogButtonBox.ActionRole)
        load.clicked.connect(self._load)
        sign = buttons.addButton("Sign selected", QDialogButtonBox.ActionRole)
        sign.clicked.connect(self._sign)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._discover()

    def _discover(self):
        from core.plugins.loader import PluginRegistry
        registry = PluginRegistry()
        self.registry = registry
        self.manifests = registry.discover(self.root)
        for manifest in self.manifests:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(manifest.id))
            self.table.setItem(row, 1, QTableWidgetItem(manifest.name))
            self.table.setItem(row, 2, QTableWidgetItem(manifest.version))
            self.table.setItem(row, 3, QTableWidgetItem(manifest.plugin_type))
            from core.plugins.integrity import verify_plugin
            signed = verify_plugin(os.path.join(self.root, manifest.id))
            self.table.setItem(row, 4, QTableWidgetItem(
                "yes" if signed else "unsigned"))
            self.table.setItem(row, 5, QTableWidgetItem(
                ", ".join(manifest.permissions)))
        self.status.setText(
            f"{len(self.manifests)} manifest(s) found in {self.root}")

    def _sign(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        manifest = self.manifests[rows[0].row()]
        try:
            from core.plugins.integrity import sign_plugin
            sign_plugin(os.path.join(self.root, manifest.id))
        except Exception as exc:
            self.status.setText(f"Sign failed: {exc}")
            return
        self.table.setItem(rows[0].row(), 4, QTableWidgetItem("yes"))
        self.status.setText(f"Signed {manifest.id}")

    def _load(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        manifest = self.manifests[rows[0].row()]
        answer = QMessageBox.question(
            self, "Load plugin",
            f"Load {manifest.name} {manifest.version}?\n\n"
            "Plugins run with your user permissions.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            if manifest.plugin_type == "wasm":
                from core.plugins.integrity import verify_plugin
                folder = os.path.join(self.root, manifest.id)
                if not verify_plugin(folder):
                    unsigned = QMessageBox.question(
                        self, "Unsigned plugin",
                        "This WASM plugin has no valid signature. Load it "
                        "anyway?",
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    if unsigned != QMessageBox.Yes:
                        return
                from core.plugins.wasm import WasmSandbox
                sandbox = WasmSandbox(os.path.join(
                    self.root, manifest.id, manifest.entry))
                exports = sandbox.validate()
                self.wasmLoaded.emit(
                    manifest.id,
                    os.path.join(self.root, manifest.id, manifest.entry),
                    dict(manifest.params))
                self.status.setText(
                    f"Loaded WASM {manifest.id} - exports: "
                    f"{', '.join(exports)}")
                return
            api = self.registry.load(
                os.path.join(self.root, manifest.id))
        except Exception as exc:
            self.status.setText(f"Load failed: {exc}")
            return
        effects = ", ".join(api.effects) or "none"
        self.status.setText(
            f"Loaded {manifest.id} - effects: {effects}")


class EpisodeSearchDialog(QDialog):
    openRequested = Signal(str, float)

    def __init__(self, index, parent=None):
        super().__init__(parent)
        self.index = index
        self.setWindowTitle("Search across episodes")
        self.resize(820, 500)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Entity name or beat text")
        row.addWidget(self.query, 1)
        entity_btn = QPushButton("Search entity")
        entity_btn.clicked.connect(self._search_entity)
        row.addWidget(entity_btn)
        beat_btn = QPushButton("Search beats")
        beat_btn.clicked.connect(self._search_beats)
        row.addWidget(beat_btn)
        layout.addLayout(row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Project", "Time", "Description", "Path"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._open_result)
        layout.addWidget(self.table, 1)
        self.status = QLabel(f"{len(index.projects())} indexed project(s)")
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _fill(self, rows, time_key="start", text_key="description"):
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            self.table.setItem(index, 0, QTableWidgetItem(
                str(row.get("project", ""))))
            start = row.get(time_key)
            self.table.setItem(index, 1, QTableWidgetItem(
                "" if start is None else f"{float(start):.2f}s"))
            self.table.setItem(index, 2, QTableWidgetItem(
                str(row.get(text_key, ""))))
            self.table.setItem(index, 3, QTableWidgetItem(
                str(row.get("path", ""))))
        self.status.setText(f"{len(rows)} result(s)")

    def _open_result(self, row, _column):
        path = self.table.item(row, 3).text()
        time_text = self.table.item(row, 1).text().replace("s", "")
        try:
            time_value = float(time_text)
        except ValueError:
            time_value = 0.0
        if path:
            self.openRequested.emit(path, time_value)
            self.accept()

    def _search_entity(self):
        self._fill(self.index.search_entity(self.query.text()))

    def _search_beats(self):
        self._fill(self.index.search_beats(self.query.text()),
                   time_key="beat_id", text_key="summary")


class VersionDiffDialog(QDialog):
    def __init__(self, diff, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Version diff")
        self.resize(680, 440)
        layout = QVBoxLayout(self)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        lines = [
            f"segments: {diff.get('segments_before')} -> "
            f"{diff.get('segments_after')}",
            f"settings changed: {', '.join(diff.get('settings_changes', [])) or 'none'}",
        ]
        for row in diff.get("narration_changes", []):
            lines.append(
                f"segment {row['segment']}: {row['before']!r} -> "
                f"{row['after']!r}")
        text.setPlainText("\n".join(lines))
        layout.addWidget(text, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class VersionHistoryDialog(QDialog):
    def __init__(self, versions, approvals=None, current_payload=None,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Project versions")
        self.resize(760, 440)
        layout = QVBoxLayout(self)
        self.current_payload = current_payload or {}
        self.payloads = {version.get("id", ""): version.get("payload", {})
                         for version in versions}
        approval_map = {row.get("version_id", ""): row.get("status", "")
                        for row in approvals or []}
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["When", "Label", "Segments", "Approval"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for version in versions:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(
                str(version.get("created_at", ""))))
            self.table.setItem(row, 1, QTableWidgetItem(
                str(version.get("label", ""))))
            item = QTableWidgetItem(str(version.get("segments", 0)))
            item.setData(Qt.UserRole, version.get("id", ""))
            self.table.setItem(row, 2, item)
            self.table.setItem(row, 3, QTableWidgetItem(
                approval_map.get(version.get("id", ""), "")))
        layout.addWidget(self.table, 1)
        self.selected_id = ""
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        restore = buttons.addButton(
            "Restore selected", QDialogButtonBox.ActionRole)
        restore.clicked.connect(self._restore)
        compare = buttons.addButton(
            "Compare with current", QDialogButtonBox.ActionRole)
        compare.clicked.connect(self._compare)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _compare(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        version_id = str(self.table.item(
            rows[0].row(), 2).data(Qt.UserRole) or "")
        if version_id not in self.payloads:
            return
        from core.editor.review import diff_payloads
        VersionDiffDialog(
            diff_payloads(self.payloads[version_id],
                          self.current_payload), self).exec()

    def _restore(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        self.selected_id = str(
            self.table.item(rows[0].row(), 2).data(Qt.UserRole) or "")
        if self.selected_id:
            self.accept()


class PlanHistoryDialog(QDialog):
    """Read-only audit log of recorded agent plans."""

    def __init__(self, plans, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Agent plan history")
        self.resize(760, 460)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Intent", "Steps", "Cost", "Created"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.table)
        splitter.addWidget(self.details)
        splitter.setSizes([260, 160])
        layout.addWidget(splitter, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.plans = list(plans)
        for plan in self.plans:
            row = self.table.rowCount()
            self.table.insertRow(row)
            steps = plan.get("steps", [])
            cost = sum(float(step.get("operation", {}).get(
                "cost", {}).get("amount", 0.0)) for step in steps)
            self.table.setItem(row, 0, QTableWidgetItem(
                str(plan.get("intent", ""))))
            self.table.setItem(row, 1, QTableWidgetItem(str(len(steps))))
            self.table.setItem(row, 2, QTableWidgetItem(f"{cost:.4f}"))
            self.table.setItem(row, 3, QTableWidgetItem(
                str(plan.get("created_at", ""))))
        self.table.itemSelectionChanged.connect(self._show_details)

    def _show_details(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        plan = self.plans[rows[0].row()]
        lines = [f"Intent: {plan.get('intent', '')}",
                 f"Created: {plan.get('created_at', '')}"]
        for index, step in enumerate(plan.get("steps", []), 1):
            operation = step.get("operation", {})
            lines.append(
                f"{index}. {operation.get('kind', '')} · "
                f"{operation.get('target', '')} · "
                f"confidence {float(operation.get('confidence', 0)):.0%} · "
                f"applied={step.get('applied', False)}")
            for key, value in operation.get("after", {}).items():
                lines.append(f"   {key} → {value!r}")
        self.details.setPlainText("\n".join(lines))


class ExportQueueDialog(QDialog):
    """Inspect and edit the persisted batch export queue."""

    def __init__(self, jobs, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export queue")
        self.resize(560, 360)
        self._jobs = list(jobs)
        layout = QVBoxLayout(self)
        title = QLabel(f"{len(self._jobs)} queued export(s)")
        title.setStyleSheet("font-size:15px; font-weight:700;")
        layout.addWidget(title)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        up = QPushButton("Move up")
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("Move down")
        down.clicked.connect(lambda: self._move(1))
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove)
        clear = QPushButton("Clear all")
        clear.clicked.connect(self._clear)
        row.addWidget(up)
        row.addWidget(down)
        row.addWidget(remove)
        row.addWidget(clear)
        row.addStretch()
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Resume queue")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh()

    def _refresh(self):
        self.list.clear()
        for output, settings in self._jobs:
            width = int(settings.get("width", 0) or 0)
            height = int(settings.get("height", 0) or 0)
            self.list.addItem(
                f"{os.path.basename(output)}  |  {width} x {height}")

    def _move(self, direction):
        row = self.list.currentRow()
        target = row + direction
        if row < 0 or target < 0 or target >= len(self._jobs):
            return
        self._jobs[row], self._jobs[target] = (
            self._jobs[target], self._jobs[row])
        self._refresh()
        self.list.setCurrentRow(target)

    def _remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self._jobs.pop(row)
            self._refresh()

    def _clear(self):
        self._jobs.clear()
        self._refresh()

    def jobs(self):
        return list(self._jobs)


class SettingsHistoryDialog(QDialog):
    """Browse persisted project-setting snapshots."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Project Settings History")
        self.resize(560, 440)
        self.entries = list(entries)
        self.selected_index = -1
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            ('QListWidget { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:5px; padding:3px; }') +
            "QListWidget::item { padding:6px; }" +
            ('QListWidget::item:selected { background:' + PAINT["clip_video"] + '; color:#fff; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }'))
        layout = QVBoxLayout(self)
        title = QLabel("PROJECT SETTINGS HISTORY")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._details)
        layout.addWidget(self.list, 1)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setObjectName("mutedLabel11")
        layout.addWidget(self.detail)
        row = QHBoxLayout()
        restore = QPushButton("Restore Selected")
        restore.clicked.connect(self._restore)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addStretch()
        row.addWidget(restore)
        row.addWidget(close)
        layout.addLayout(row)
        for entry in self.entries:
            self.list.addItem(
                f"{entry.get('time', '')}  {entry.get('action', '')}")
        if self.entries:
            self.list.setCurrentRow(0)

    def _details(self, index):
        if index < 0 or index >= len(self.entries):
            self.detail.setText("")
            return
        before = self.entries[index].get("before", {})
        self.detail.setText(f"{len(before)} non-secret settings stored")

    def _restore(self):
        index = self.list.currentRow()
        if index < 0:
            return
        self.selected_index = index
        self.accept()


class BinHistoryDialog(QDialog):
    """Browse persisted media-bin operations and restore one."""

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bin History")
        self.resize(520, 420)
        self.entries = list(entries)
        self.selected_index = -1
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QLabel { color:' + PAINT["muted"] + '; }') +
            ('QListWidget { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:5px; padding:3px; }') +
            "QListWidget::item { padding:6px; }" +
            ('QListWidget::item:selected { background:' + PAINT["clip_video"] + '; color:#fff; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px; padding:6px 12px; }'))
        layout = QVBoxLayout(self)
        title = QLabel("BIN OPERATION HISTORY")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._details)
        layout.addWidget(self.list, 1)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setObjectName("mutedLabel11")
        layout.addWidget(self.detail)
        row = QHBoxLayout()
        restore = QPushButton("Restore Selected")
        restore.setObjectName("assemblePrimary")
        restore.clicked.connect(self._restore)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addStretch()
        row.addWidget(restore)
        row.addWidget(close)
        layout.addLayout(row)
        for entry in self.entries:
            self.list.addItem(
                f"{entry.get('time', '')}  {entry.get('action', '')}")
        if self.entries:
            self.list.setCurrentRow(0)

    def _details(self, index):
        if index < 0 or index >= len(self.entries):
            self.detail.setText("")
            return
        before = self.entries[index].get("before", {})
        self.detail.setText(
            f"Bins before: {len(before.get('media_bins_order', []))} | "
            f"Assignments: {len(before.get('media_bins', {}))}")

    def _restore(self):
        index = self.list.currentRow()
        if index < 0:
            return
        self.selected_index = index
        self.accept()


class PresetLibraryDialog(QDialog):
    """Visual cards for effect and transition presets."""

    def __init__(self, view, parent=None, preview=None):
        super().__init__(parent)
        self.view = view
        self.preview = preview
        self.setWindowTitle("Preset library")
        self.resize(660, 420)
        self.setStyleSheet(
            ('QDialog { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + '; }') +
            ('QTabWidget::pane { border:1px solid ' + PAINT["border"] + '; }') +
            ('QTabBar::tab { background:' + PAINT["panel"] + '; color:' + PAINT["muted"] + ';') +
            " padding:7px 18px; }" +
            ('QTabBar::tab:selected { color:#fff; background:' + PAINT["border"] + '; }') +
            ('QToolButton#presetCard { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:9px;') +
            " padding:7px; font-weight:600; }" +
            ('QToolButton#presetCard:hover { background:' + PAINT["raised"] + ';') +
            (' border-color:' + PAINT["accent"] + '; }') +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:6px 14px; }")

        tabs = QTabWidget()
        tabs.addTab(self._page([
            ("Brighten", "Brighten", PAINT["caption_hi"], PAINT["rose"]),
            ("Cinematic", "Cinematic", PAINT["faint"], PAINT["muted"]),
            ("Soft fade", "Soft fade", PAINT["faint"], PAINT["faint"]),
            ("Punchy", "Punchy", PAINT["danger"], PAINT["amber"]),
            ("Reset", "Reset effects", PAINT["border_strong"], PAINT["border_strong"]),
        ], effect=True, preview=self.preview), "Effects")
        tabs.addTab(self._page([
            ("Fade", "fade", PAINT["faint"], PAINT["text"]),
            ("Wipe left", "wipeleft", PAINT["faint"], PAINT["amber"]),
            ("Wipe right", "wiperight", PAINT["faint"], PAINT["amber"]),
            ("Slide left", "slideleft", PAINT["teal"], PAINT["amber"]),
            ("Circle", "circleopen", PAINT["danger"], PAINT["amber"]),
        ], effect=False, preview=self.preview), "Transitions")
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.setStyleSheet(
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:6px 14px; }")
        layout.addWidget(buttons)

    def _thumb(self, start, end, preview=None):
        pixmap = QPixmap(150, 78)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        if preview is not None and not preview.isNull():
            frame = preview.scaled(
                150, 78, Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation)
            source_x = max(0, (frame.width() - 150) // 2)
            source_y = max(0, (frame.height() - 78) // 2)
            painter.drawPixmap(
                0, 0, frame, source_x, source_y, 150, 78)
            tint = QLinearGradient(0, 0, 150, 78)
            color_a = QColor(start)
            color_b = QColor(end)
            color_a.setAlpha(105)
            color_b.setAlpha(55)
            tint.setColorAt(0.0, color_a)
            tint.setColorAt(1.0, color_b)
            painter.setBrush(tint)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(0, 0, 150, 78, 8, 8)
        else:
            gradient = QLinearGradient(0, 0, 150, 78)
            gradient.setColorAt(0.0, QColor(start))
            gradient.setColorAt(1.0, QColor(end))
            painter.setBrush(gradient)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(0, 0, 150, 78, 8, 8)
        painter.end()
        return QIcon(pixmap)

    def _page(self, cards, effect, preview=None):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(14, 14, 14, 14)
        grid.setSpacing(10)
        for index, (label, value, start, end) in enumerate(cards):
            button = QToolButton()
            button.setObjectName("presetCard")
            button.setText(label)
            button.setIcon(self._thumb(start, end, preview))
            button.setIconSize(QSize(150, 78))
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setFixedSize(176, 126)
            if effect:
                button.clicked.connect(
                    lambda checked=False, n=value:
                    (self.view.apply_effect_preset(n), self.accept()))
            else:
                button.clicked.connect(
                    lambda checked=False, s=value:
                    (self.view.apply_transition_preset(s), self.accept()))
            grid.addWidget(button, index // 3, index % 3)
        grid.setRowStretch(3, 1)
        return page


class MediaCardDelegate(QStyledItemDelegate):
    """Premium asset card: thumbnail, type, duration and resolution."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view_mode = "grid"

    def sizeHint(self, option, index):
        if self.view_mode == "list":
            return QSize(280, 48)
        return QSize(EDITOR.media_card_w, EDITOR.media_card_h)

    def _paint_list(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect).adjusted(3, 3, -3, -3)
        selected = bool(option.state & QStyle.State_Selected)
        painter.fillRect(rect, QColor(
            PAINT["raised"] if selected else EDITOR.panel_raised))
        painter.setPen(QPen(QColor(
            EDITOR.accent if selected else EDITOR.border), 1))
        painter.drawRoundedRect(rect, 5, 5)
        thumb_rect = QRectF(rect.left() + 5, rect.top() + 4, 58,
                            rect.height() - 8)
        icon = index.data(Qt.DecorationRole)
        pixmap = None
        if isinstance(icon, QIcon):
            pixmap = icon.pixmap(thumb_rect.size().toSize())
        if pixmap is None or pixmap.isNull():
            meta = index.data(Qt.UserRole + 1) or {}
            kind = meta.get("kind", "video")
            name = "waveform" if kind == "audio" else (
                "image" if kind in ("image", "images") else "film")
            pixmap = icon_pixmap(name, EDITOR.text_muted, 22)
        painter.drawPixmap(thumb_rect, pixmap, QRectF(pixmap.rect()))
        meta = index.data(Qt.UserRole + 1) or {}
        painter.setPen(QColor(EDITOR.text))
        font = painter.font()
        font.setPointSize(9)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        name = index.data(Qt.DisplayRole) or ""
        painter.drawText(
            QRectF(thumb_rect.right() + 8, rect.top() + 5,
                   rect.width() - 150, 16),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(name, Qt.ElideRight,
                               int(rect.width() - 150)))
        detail = "  ".join(str(v) for v in (
            str(meta.get("kind", "")).title(), meta.get("resolution"),
            self._format_duration(meta["duration"])
            if meta.get("duration") else None) if v)
        painter.setPen(QColor(EDITOR.text_muted))
        font.setPointSize(8)
        painter.setFont(font)
        painter.drawText(
            QRectF(thumb_rect.right() + 8, rect.top() + 23,
                   rect.width() - 80, 14),
            Qt.AlignLeft | Qt.AlignVCenter, detail)
        painter.restore()

    def paint(self, painter, option, index):
        if self.view_mode == "list":
            self._paint_list(painter, option, index)
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect).adjusted(3, 3, -3, -3)
        selected = bool(option.state & QStyle.State_Selected)
        path = QPainterPath()
        path.addRoundedRect(rect, EDITOR.radius_md, EDITOR.radius_md)
        painter.fillPath(
            path, QColor(PAINT["raised"] if selected else EDITOR.panel_raised))
        painter.setPen(QPen(
            QColor(EDITOR.accent if selected else EDITOR.border),
            1.5 if selected else 1))
        painter.drawPath(path)

        thumb_rect = QRectF(rect.left() + 7, rect.top() + 7,
                            rect.width() - 14, 68)
        icon = index.data(Qt.DecorationRole)
        pixmap = None
        if isinstance(icon, QIcon):
            pixmap = icon.pixmap(thumb_rect.size().toSize())
        if pixmap is None or pixmap.isNull():
            meta = index.data(Qt.UserRole + 1) or {}
            kind = meta.get("kind", "video")
            name = "waveform" if kind == "audio" else (
                "image" if kind in ("image", "images") else "film")
            pixmap = icon_pixmap(name, EDITOR.text_muted, 28)
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(thumb_rect, 5, 5)
        painter.setClipPath(clip)
        painter.drawPixmap(
            thumb_rect, pixmap,
            QRectF(pixmap.rect()))
        overlay = QLinearGradient(
            thumb_rect.left(), thumb_rect.top(),
            thumb_rect.left(), thumb_rect.bottom())
        overlay.setColorAt(0.55, QColor(0, 0, 0, 0))
        overlay.setColorAt(1.0, QColor(0, 0, 0, 150))
        painter.fillRect(thumb_rect, overlay)
        painter.restore()

        meta = index.data(Qt.UserRole + 1) or {}
        kind = str(meta.get("kind", "video")).upper()
        kind = "IMAGE" if kind == "IMAGES" else kind
        painter.setPen(QColor(EDITOR.accent_soft))
        font = painter.font()
        font.setPointSize(7)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(thumb_rect.left() + 5, thumb_rect.top() + 4, 80, 14),
            Qt.AlignLeft | Qt.AlignVCenter, kind)
        duration = meta.get("duration")
        if duration:
            badge = QRectF(thumb_rect.right() - 45,
                           thumb_rect.bottom() - 20, 40, 15)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 175))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor(PAINT["paper"]))
            painter.drawText(
                badge, Qt.AlignCenter, self._format_duration(duration))

        name = index.data(Qt.DisplayRole) or ""
        painter.setPen(QColor(EDITOR.text))
        font = painter.font()
        font.setPointSize(8)
        font.setBold(False)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        painter.drawText(
            QRectF(rect.left() + 8, rect.bottom() - 28,
                   rect.width() - 16, 16),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(name, Qt.ElideRight, int(rect.width() - 16)))
        resolution = meta.get("resolution")
        if resolution:
            painter.setPen(QColor(EDITOR.text_muted))
            font.setPointSize(7)
            painter.setFont(font)
            painter.drawText(
                QRectF(rect.left() + 8, rect.bottom() - 15,
                       rect.width() - 16, 12),
                Qt.AlignLeft | Qt.AlignVCenter, resolution)
        painter.restore()

    @staticmethod
    def _format_duration(seconds):
        seconds = max(0, float(seconds))
        return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


class BinDropList(QTreeWidget):
    """Hierarchical drop target for assigning media to a user bin."""

    mediaDropped = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setFixedHeight(104)
        self.setStyleSheet(
            ('QTreeWidget { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:5px; }') +
            "QTreeWidget::item { padding:3px; }" +
            ('QTreeWidget::item:selected { background:' + PAINT["clip_video"] + '; }'))

    def set_bins(self, names):
        self.clear()
        root = QTreeWidgetItem(["Unassigned"])
        root.setData(0, Qt.UserRole, "")
        self.addTopLevelItem(root)
        nodes = {}
        for name in names:
            parts = [part for part in name.split("/") if part]
            parent_path = ""
            for part in parts:
                path = f"{parent_path}/{part}".strip("/")
                if path not in nodes:
                    item = QTreeWidgetItem([part])
                    item.setData(0, Qt.UserRole, path)
                    if parent_path:
                        nodes[parent_path].addChild(item)
                    else:
                        self.addTopLevelItem(item)
                    nodes[path] = item
                parent_path = path
        self.expandAll()

    def dropEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if item is None:
            event.ignore()
            return
        bin_name = item.data(0, Qt.UserRole) or ""
        source = event.source()
        path = ""
        if isinstance(source, MediaBin) and source.currentItem() is not None:
            path = source.currentItem().data(Qt.UserRole)
        elif event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls:
                path = urls[0].toLocalFile()
        if path:
            self.mediaDropped.emit(path, bin_name)
            event.acceptProposedAction()
        else:
            event.ignore()


class MediaBin(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(144, 68))
        self.setGridSize(QSize(EDITOR.media_card_w, EDITOR.media_card_h))
        self.setItemDelegate(MediaCardDelegate(self))
        self.setResizeMode(QListWidget.Adjust)
        self.setDragEnabled(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMinimumHeight(140)
        self.setMaximumHeight(160)
        self.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setSpacing(4)
        self.filter_kind = "all"
        self.search_text = ""
        self.used_paths = set()
        self.bin_filter = "all"
        self.bin_map = {}
        self.view_mode = "grid"

    def set_view_mode(self, mode: str):
        """Grid cards or compact list rows (same items/filters)."""
        self.view_mode = "list" if mode == "list" else "grid"
        delegate = self.itemDelegate()
        if isinstance(delegate, MediaCardDelegate):
            delegate.view_mode = self.view_mode
        if self.view_mode == "list":
            self.setViewMode(QListWidget.ListMode)
            self.setGridSize(QSize(0, 48))
            hint = QSize(280, 48)
        else:
            self.setViewMode(QListWidget.IconMode)
            self.setGridSize(QSize(EDITOR.media_card_w,
                                   EDITOR.media_card_h))
            hint = QSize(EDITOR.media_card_w, EDITOR.media_card_h)
        for row in range(self.count()):
            self.item(row).setSizeHint(hint)
        self.viewport().update()

    @staticmethod
    def _category(path: str) -> str:
        suffix = os.path.splitext(path)[1].lower()
        if suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            return "images"
        if suffix in (".wav", ".mp3", ".m4a", ".flac", ".ogg"):
            return "audio"
        return "video"

    def _apply_visibility(self):
        query = self.search_text.lower()
        for index in range(self.count()):
            item = self.item(index)
            if self.filter_kind == "unused":
                visible = item.data(Qt.UserRole) not in self.used_paths
            else:
                visible = (self.filter_kind == "all"
                           or self._category(item.data(Qt.UserRole))
                           == self.filter_kind)
            if query:
                visible = visible and query in item.text().lower()
            if visible and self.bin_filter != "all":
                assigned = self.bin_map.get(item.data(Qt.UserRole))
                if self.bin_filter == "unassigned":
                    visible = not assigned
                else:
                    visible = assigned == self.bin_filter
            item.setHidden(not visible)

    def set_filter(self, kind: str):
        self.filter_kind = kind
        self._apply_visibility()

    def set_used(self, paths):
        self.used_paths = set(paths)
        if self.filter_kind == "unused":
            self._apply_visibility()

    def set_bins(self, mapping):
        self.bin_map = dict(mapping)
        self._apply_visibility()

    def set_bin_filter(self, name):
        self.bin_filter = name
        self._apply_visibility()

    def set_search(self, text: str):
        self.search_text = text
        self._apply_visibility()

    def sort_by(self, key: str):
        if key == "file":
            return
        items = [self.takeItem(0) for _ in range(self.count())]
        items = [item for item in items if item is not None]

        def value(item):
            meta = item.data(Qt.UserRole + 1) or {}
            if key == "name":
                return item.text().lower()
            if key == "duration":
                return float(meta.get("duration") or 0.0)
            if key == "resolution":
                return str(meta.get("resolution") or "")
            return item.text().lower()

        for item in sorted(items, key=value):
            self.addItem(item)
        self._apply_visibility()

    def add_media(self, path: str):
        path = os.path.abspath(path)
        for index in range(self.count()):
            if self.item(index).data(Qt.UserRole) == path:
                self.item(index).setHidden(
                    self.filter_kind != "all"
                    and self._category(path) != self.filter_kind)
                return
        item = QListWidgetItem(os.path.basename(path))
        item.setData(Qt.UserRole, path)
        suffix = os.path.splitext(path)[1].lower()
        kind = self._category(path)
        meta = {"kind": kind, "duration": None, "resolution": None,
                "fps": None, "has_audio": False}
        if kind == "images":
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                item.setIcon(QIcon(pixmap.scaled(
                    144, 68, Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation)))
                meta["resolution"] = f"{pixmap.width()} x {pixmap.height()}"
        # Do not run ffprobe for every media-bin item while opening a large
        # project. Metadata is filled lazily when the item is selected.
        else:
            meta["probed"] = False
        item.setData(Qt.UserRole + 1, meta)
        item.setSizeHint(QSize(280, 48) if self.view_mode == "list"
                         else QSize(EDITOR.media_card_w,
                                    EDITOR.media_card_h))
        item.setToolTip(
            f"{os.path.basename(path)}\n{kind.title()}"
            + (f"\n{meta['resolution']}" if meta["resolution"] else "")
            + (f"\n{meta['fps']:.2f} fps" if meta.get("fps") else "")
            + (f"\n{meta['duration']:.1f}s" if meta["duration"] else "")
            + ("\nAudio: yes" if meta.get("has_audio") else ""))
        self.addItem(item)
        self._apply_visibility()

    def startDrag(self, actions):
        item = self.currentItem()
        if item is None:
            return
        path = item.data(Qt.UserRole)
        if not path:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path)])
        mime.setText(path)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)


class PreviewAudioWorker(QThread):
    ready = Signal(str)
    failed = Signal(str)

    def __init__(self, timeline, start, end, parent=None):
        super().__init__(parent)
        self.timeline = Timeline.from_dict(timeline.to_dict())
        self.range_start = start
        self.range_end = end

    def run(self):
        from core.editor.preview import render_preview_audio
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="assemble_preview_")
        os.close(fd)
        try:
            render_preview_audio(self.timeline, self.range_start,
                                 self.range_end, path)
            self.ready.emit(path)
        except Exception as exc:
            try:
                os.remove(path)
            except OSError:
                pass
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ProxyWorker(QThread):
    done = Signal(int)
    failed = Signal(str)

    def __init__(self, project_path, sources, width=540, parent=None):
        super().__init__(parent)
        self.project_path = project_path
        self.sources = list(sources)
        self.width = int(width)

    def run(self):
        count = 0
        try:
            for source in self.sources:
                build_proxy(self.project_path, source, width=self.width)
                count += 1
            self.done.emit(count)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class TimelineRenderWorker(QThread):
    progress = Signal(float)
    done = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, timeline, output_path, settings, parent=None,
                 work_dir=None, sequence_map=None):
        super().__init__(parent)
        self.timeline = Timeline.from_dict(timeline.to_dict())
        self.output_path = output_path
        self.settings = dict(settings)
        self.work_dir = work_dir
        self.sequence_map = copy.deepcopy(sequence_map or {})
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()
        self.pause_event.clear()

    def pause(self):
        self.pause_event.set()

    def resume(self):
        self.pause_event.clear()

    def run(self):
        try:
            from core.editor.render import render_timeline
            render_timeline(self.timeline, self.output_path, self.settings,
                            on_progress=self.progress.emit,
                            work_dir=self.work_dir,
                            cancel_event=self.cancel_event,
                            pause_event=self.pause_event,
                            sequence_map=self.sequence_map)
            self.done.emit(self.output_path)
        except Exception as exc:
            if self.cancel_event.is_set() or "cancel" in str(exc).lower():
                self.cancelled.emit()
            else:
                self.failed.emit(f"{type(exc).__name__}: {exc}")


class PreviewRenderWorker(QThread):
    progress = Signal(float)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, timeline, settings, parent=None):
        super().__init__(parent)
        self.timeline = Timeline.from_dict(timeline.to_dict())
        self.settings = dict(settings)

    def run(self):
        from core.editor.render import render_timeline
        fd, path = tempfile.mkstemp(suffix=".mp4", prefix="assemble_preview_")
        os.close(fd)
        try:
            render_timeline(
                self.timeline, path, self.settings,
                on_progress=self.progress.emit)
            self.done.emit(path)
        except Exception as exc:
            try:
                os.remove(path)
            except OSError:
                pass
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class FrameExtractor(QThread):
    ready = Signal(str, float)
    failed = Signal(str)

    def __init__(self, source: str, seconds: float, parent=None,
                 generation=0):
        super().__init__(parent)
        self.source = source
        self.seconds = seconds
        self.generation = generation
        self._process = None

    def cancel(self):
        self.requestInterruption()
        if self._process is not None:
            try:
                self._process.kill()
            except Exception:
                pass

    def run(self):
        try:
            suffix = os.path.splitext(self.source)[1].lower()
            if suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                self.ready.emit(self.source, self.seconds)
                return
            fd, path = tempfile.mkstemp(suffix=".png", prefix="assemble_")
            os.close(fd)
            # Frame-accurate seek: -ss before -i with re-encode of one
            # frame is exact for the requested timestamp.
            self._process = subprocess.Popen(
                [tool_path("ffmpeg"), "-ss", f"{max(0, self.seconds):.3f}", "-i",
                 self.source, "-frames:v", "1", "-q:v", "2", "-y", path],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True,
                creationflags=(subprocess.CREATE_NO_WINDOW
                               if os.name == "nt" else 0))
            _out, err = self._process.communicate(timeout=30)
            result = type("R", (), {"returncode": self._process.returncode,
                                    "stderr": err or ""})()
            if result.returncode != 0 or not os.path.exists(path):
                raise RuntimeError(result.stderr[-300:])
            self.ready.emit(path, self.seconds)
        except Exception as exc:
            self.failed.emit(str(exc))


class PlaybackFrameStream(QThread):
    """Continuously decode one clip chunk with FFmpeg rawvideo."""

    frameReady = Signal(QImage, float)
    failed = Signal(str)

    def __init__(self, source, start, duration, fps, width, height,
                 rate=1.0, reverse=False, parent=None):
        super().__init__(parent)
        self.source = source
        self.start_time = max(0.0, float(start))
        self.duration = max(0.2, float(duration))
        self.fps = max(1, int(fps))
        self.width = max(16, int(width))
        self.height = max(16, int(height))
        self.rate = max(0.25, min(4.0, float(rate)))
        self.reverse = bool(reverse)
        self._process = None

    def stop(self):
        self.requestInterruption()
        process = self._process
        if process is not None:
            process.terminate()

    def run(self):
        import shutil
        import subprocess
        ffmpeg = tool_path("ffmpeg")
        if not ffmpeg:
            self.failed.emit("ffmpeg not found")
            return
        args = [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-hwaccel", "auto", "-threads", "2",
            "-ss", f"{self.start_time:.3f}", "-t", f"{self.duration:.3f}",
            "-i", self.source,
            "-vf", (f"scale={self.width}:{self.height}:"
                    "force_original_aspect_ratio=decrease,"
                    f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,"
                    f"fps={self.fps}"
                    + (",reverse" if self.reverse else "")),
            "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        try:
            self._process = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                startupinfo=startup)
        except OSError as exc:
            self.failed.emit(str(exc))
            return
        frame_size = self.width * self.height * 3
        interval = 1.0 / (self.fps * self.rate)
        next_at = time.monotonic()
        index = 0
        try:
            while not self.isInterruptionRequested():
                data = self._process.stdout.read(frame_size)
                if not data or len(data) < frame_size:
                    break
                image = QImage(data, self.width, self.height,
                               self.width * 3, QImage.Format_RGB888).copy()
                self.frameReady.emit(image, index / self.fps)
                index += 1
                next_at += interval
                delay = next_at - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                else:
                    next_at = time.monotonic()
        finally:
            if self._process is not None:
                try:
                    self._process.terminate()
                    self._process.wait(timeout=1)
                except Exception:
                    pass
                self._process = None


class PlaybackPrefetchWorker(QThread):
    """Decode a short run of future frames in one FFmpeg process."""

    ready = Signal(object, str)

    def __init__(self, source, start, duration, fps, parent=None):
        super().__init__(parent)
        self.source = source
        self.start_time = max(0.0, float(start))
        self.span = max(0.1, float(duration))
        self.fps = max(1, int(fps))

    def run(self):
        directory = tempfile.mkdtemp(prefix="assemble_prefetch_")
        try:
            pattern = os.path.join(directory, "f_%05d.png")
            result = subprocess.run([
                tool_path("ffmpeg"), "-ss", f"{self.start_time:.3f}",
                "-t", f"{self.span:.3f}", "-i", self.source,
                "-vf", f"fps={self.fps}", "-q:v", "2", "-y", pattern,
            ], capture_output=True, text=True, timeout=60,
                creationflags=(subprocess.CREATE_NO_WINDOW
                               if os.name == "nt" else 0))
            if result.returncode != 0:
                return
            frames = []
            for index, name in enumerate(sorted(os.listdir(directory))):
                if not name.endswith(".png"):
                    continue
                image = QImage(os.path.join(directory, name))
                if not image.isNull():
                    frames.append((
                        self.start_time + index / self.fps,
                        image.copy()))
            if frames:
                self.ready.emit(frames, self.source)
        except Exception:
            return
        finally:
            shutil.rmtree(directory, ignore_errors=True)


class MotionTrackWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, source, start, duration, point, parent=None):
        super().__init__(parent)
        self.source = source
        self.start_time = max(0.0, float(start))
        self.duration = max(0.2, float(duration))
        self.point = point

    def run(self):
        try:
            from core.editor.tracking import track_point
            points = track_point(
                self.source, self.start, self.duration,
                self.point[0], self.point[1])
            self.done.emit(points)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class MulticamSyncWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, paths, start, duration, parent=None):
        super().__init__(parent)
        self.paths = list(paths)
        self.start = max(0.0, float(start))
        self.duration = max(0.5, float(duration))

    def run(self):
        try:
            from core.editor.multicam import sync_angles
            offsets = sync_angles(self.paths, self.start, self.duration)
            self.done.emit(offsets)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ParallelRenderWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(int, int)
    failed = Signal(str)

    def __init__(self, jobs, max_workers=2, parent=None):
        super().__init__(parent)
        self.jobs = list(jobs)
        self.max_workers = max(1, int(max_workers))

    def run(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from core.editor.render import render_timeline
        done = 0
        errors = []
        try:
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                futures = {
                    pool.submit(render_timeline, timeline, output, settings):
                        output
                    for output, settings, timeline in self.jobs
                }
                for future in as_completed(futures):
                    output = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        errors.append(f"{output}: {exc}")
                    done += 1
                    self.progress.emit(done, len(self.jobs), output)
            self.finished_ok.emit(done - len(errors), len(self.jobs))
            if errors:
                self.failed.emit("; ".join(errors[:3]))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ShortRenderWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, timeline, output, settings, parent=None):
        super().__init__(parent)
        self.timeline = timeline
        self.output = output
        self.settings = settings

    def run(self):
        try:
            from core.editor.render import render_timeline
            render_timeline(self.timeline, self.output, self.settings)
            self.done.emit(self.output)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class NarrationRegenWorker(QThread):
    ready = Signal(dict)
    failed = Signal(str)

    def __init__(self, project, segment_ids, output_dir, parent=None):
        super().__init__(parent)
        self.project = project
        self.segment_ids = list(segment_ids)
        self.output_dir = output_dir

    def run(self):
        try:
            from core.audio.regenerate import regenerate_narration
            results = regenerate_narration(
                self.project, self.segment_ids, self.output_dir)
            self.ready.emit(results)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class WaveformWorker(QThread):
    ready = Signal(str, int, float, float, object)

    def __init__(self, requests, parent=None):
        super().__init__(parent)
        self.requests = list(requests)

    def run(self):
        cache = MediaCache()
        for path, width, start, duration in self.requests:
            try:
                peaks = cache.waveform(path, width, start, duration)
            except Exception:
                peaks = []
            self.ready.emit(path, width, start, duration, peaks)


class TimelineThumbnailWorker(QThread):
    ready = Signal(str, float, object)

    def __init__(self, requests, parent=None):
        super().__init__(parent)
        self.requests = list(requests)

    def run(self):
        cache = MediaCache()
        for source, seconds in self.requests:
            if not source or not os.path.exists(source):
                continue
            path = cache.thumbnail(source, seconds, 180)
            if not path:
                continue
            try:
                image = QImage(path)
                if not image.isNull():
                    self.ready.emit(source, seconds, image)
            except Exception:
                continue


class MpvPreview(QWidget):
    """GPU-backed libmpv surface embedded over the program monitor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(('background:' + PAINT["ink"] + ';'))
        self.player = None
        self.path = ""

    def _ensure_player(self):
        if self.player is not None:
            return True
        try:
            import os
            import sys
            root = os.path.dirname(os.path.abspath(sys.executable))
            base = os.path.join(root, "runtime", "mpv")
            if not os.path.isdir(base):
                base = os.path.join(root, "_internal", "runtime", "mpv")
            if not os.path.isdir(base):
                base = os.path.abspath("runtime/mpv")
            os.environ["PATH"] = base + os.pathsep + os.environ.get("PATH", "")
            if base not in sys.path:
                sys.path.insert(0, base)
            import mpv
            self.player = mpv.MPV(
                wid=int(self.winId()), vo="gpu", hwdec="auto",
                input_default_bindings=False, osc=False,
                input_vo_keyboard=False, volume=100,
                ao="wasapi", audio_device="auto")
            return True
        except Exception:
            self.player = None
            return False

    def play(self, path, start=0.0):
        if not path or not os.path.exists(path) or not self._ensure_player():
            return False
        self.path = path
        self.player.play(path)
        try:
            self.player.wait_until_playing(timeout=3)
            self.player.aid = "1"
            self.player.volume = 100
        except Exception:
            pass
        if start > 0.05:
            try:
                self.player.seek(start, reference="absolute",
                                 precision="exact")
            except Exception:
                pass
        self.player.pause = False
        return True

    def pause(self):
        if self.player is not None:
            self.player.pause = True

    def stop(self):
        if self.player is not None:
            self.player.pause = True
            self.player.command("stop")

    def time_pos(self):
        if self.player is None:
            return None
        try:
            return self.player.time_pos
        except Exception:
            return None


class ProgramMonitor(QLabel):
    """Fit the frame while filling the sides with a blurred copy."""

    def __init__(self, text="Timeline Preview", parent=None):
        super().__init__(text, parent)
        self._frame = None
        self._background = None
        self._background_key = None
        self._foreground = None
        self._foreground_key = None
        self._surface = QColor(PAINT["ink"])
        self.setAlignment(Qt.AlignCenter)

    def set_surface(self, color):
        self._surface = QColor(color)
        self.update()

    def setText(self, text):
        self._frame = None
        self._background = None
        self._background_key = None
        self._foreground = None
        self._foreground_key = None
        super().setText(text)

    def set_frame(self, pixmap):
        # Keep cached background/foreground: paintEvent keys them by the
        # frame's cacheKey + widget size, so a new frame recomputes cheaply
        # and repaints of the same frame are pure pixmap blits.
        self._frame = pixmap if pixmap and not pixmap.isNull() else None
        self.update()

    def _blurred_cover(self):
        """Blurred backdrop, cached per frame+size.

        Previously this PNG-encoded the full-size frame, ran a PIL
        GaussianBlur, PNG-encoded again and decoded — on every frame,
        because set_frame() cleared the cache. Playback could not hold
        30 fps. Now the blur is faked with a tiny downscale/upscale
        (visually equivalent for a dimmed backdrop) and cached, so a
        repaint is a blit and a new frame costs two small scales.
        """
        if self._frame is None or self.width() <= 0 or self.height() <= 0:
            return None
        key = (self._frame.cacheKey(), self.width(), self.height())
        if self._background is not None and self._background_key == key:
            return self._background
        tiny = self._frame.scaled(
            96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._background = tiny.scaled(
            self.size(), Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation)
        self._background_key = key
        return self._background

    def _fitted_foreground(self):
        if self._frame is None or self.width() <= 0 or self.height() <= 0:
            return None
        key = (self._frame.cacheKey(), self.width(), self.height())
        if self._foreground is not None and self._foreground_key == key:
            return self._foreground
        self._foreground = self._frame.scaled(
            self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._foreground_key = key
        return self._foreground

    def paintEvent(self, event):
        if self._frame is None:
            painter = QPainter(self)
            painter.fillRect(self.rect(), self._surface)
            painter.end()
            super().paintEvent(event)
            return
        painter = QPainter(self)
        background = self._blurred_cover()
        if background is not None:
            x = (self.width() - background.width()) // 2
            y = (self.height() - background.height()) // 2
            painter.drawPixmap(x, y, background)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 45))
        foreground = self._fitted_foreground()
        if foreground is not None:
            painter.drawPixmap(
                (self.width() - foreground.width()) // 2,
                (self.height() - foreground.height()) // 2,
                foreground)
        painter.end()


class KeyframeLane(QWidget):
    """Dedicated keyframe lane for the selected clip (v9 basics).

    One row per animated parameter (opacity/scale/rotation/position/
    volume), clip-local time across the lane width. Click empty row
    space to add a keyframe at the interpolated value, drag a diamond
    to retime it, right-click or Delete removes the selected diamond,
    click also seeks the playhead. Edits emit the same
    editFinished(before, after, label) contract as the canvas, so
    undo/autosave behave identically.
    """

    editFinished = Signal(object, object, str)
    seekRequested = Signal(float)

    ROW_H = 18
    LABEL_W = 76

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timeline = None
        self.clip_id = None
        self.playhead = 0.0
        self._selected = None      # (param, index)
        self._drag = None          # (param, index, before)
        self.setMinimumHeight(self.ROW_H * 5 + 6)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Keyframe lane")
        self.setToolTip(
            "Keyframe lane: click a row to add, drag a diamond to "
            "retime, right-click/Delete removes")

    def set_context(self, timeline, clip_id, playhead=0.0):
        self.timeline = timeline
        self.clip_id = clip_id
        self.playhead = float(playhead or 0.0)
        self._selected = None
        self.update()

    def set_playhead(self, seconds):
        self.playhead = float(seconds or 0.0)
        self.update()

    def _clip(self):
        if self.timeline is None or self.clip_id is None:
            return None
        return self.timeline.find(self.clip_id)

    def _x_at(self, clip, local_time):
        span = max(1, self.width() - self.LABEL_W - 12)
        frac = max(0.0, min(1.0, local_time / max(0.05, clip.duration)))
        return self.LABEL_W + frac * span

    def _time_at(self, clip, x):
        span = max(1, self.width() - self.LABEL_W - 12)
        frac = max(0.0, min(1.0, (x - self.LABEL_W) / span))
        return frac * max(0.05, clip.duration)

    def _row_at(self, y):
        from core.editor.keyframe_lane import LANE_PARAMS
        index = int((y - 3) // self.ROW_H)
        if 0 <= index < len(LANE_PARAMS):
            return LANE_PARAMS[index][0]
        return None

    def _hit(self, clip, pos):
        from core.editor.keyframe_lane import lane_rows
        param = self._row_at(pos.y())
        if param is None:
            return None
        for row in lane_rows(clip):
            if row["param"] != param:
                continue
            for index, point in enumerate(row["points"]):
                x = self._x_at(clip, float(point.get("time", 0.0)))
                if abs(pos.x() - x) <= 7:
                    return param, index
        return None

    def paintEvent(self, event):
        from core.editor.keyframe_lane import lane_rows
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(PAINT["inset"]))
        clip = self._clip()
        if clip is None:
            painter.setPen(QColor(PAINT["muted"]))
            painter.drawText(8, 16, "Keyframes: select a clip")
            painter.end()
            return
        for row_index, row in enumerate(lane_rows(clip)):
            y = 3 + row_index * self.ROW_H
            mid = y + self.ROW_H // 2
            painter.setPen(QColor(PAINT["muted"]))
            painter.drawText(6, mid + 4, row["label"])
            painter.setPen(QPen(QColor(PAINT["border"]), 1))
            painter.drawLine(self.LABEL_W, mid,
                             self.width() - 12, mid)
            for index, point in enumerate(row["points"]):
                x = self._x_at(clip, float(point.get("time", 0.0)))
                selected = self._selected == (row["param"], index)
                painter.setBrush(QColor(
                    PAINT["amber"] if selected else PAINT["teal"]))
                painter.setPen(QPen(QColor(PAINT["ink"]), 1))
                diamond = QPolygon([
                    QPoint(int(x), mid - 6), QPoint(int(x) + 6, mid),
                    QPoint(int(x), mid + 6), QPoint(int(x) - 6, mid)])
                painter.drawPolygon(diamond)
        local = self.playhead - clip.start
        if 0.0 <= local <= clip.duration:
            x = self._x_at(clip, local)
            painter.setPen(QPen(QColor(PAINT["accent_text"]), 1))
            painter.drawLine(int(x), 0, int(x), self.height())
        painter.end()

    def mousePressEvent(self, event):
        clip = self._clip()
        if clip is None:
            return
        self.setFocus()
        pos = event.position()
        hit = self._hit(clip, pos)
        if event.button() == Qt.RightButton:
            if hit is not None:
                self._delete(clip, hit)
            return
        if event.button() != Qt.LeftButton:
            return
        before = copy.deepcopy(self.timeline.clips)
        if hit is not None:
            self._selected = hit
            self._drag = (hit[0], hit[1], before)
        else:
            param = self._row_at(pos.y())
            if param is None or pos.x() < self.LABEL_W:
                return
            from core.editor.keyframe_lane import add_keyframe
            index = add_keyframe(
                clip, param, self._time_at(clip, pos.x()))
            self._selected = (param, index)
            self._drag = (param, index, before)
        self.seekRequested.emit(
            clip.start + self._time_at(clip, pos.x()))
        self.update()

    def mouseMoveEvent(self, event):
        clip = self._clip()
        if clip is None or self._drag is None:
            return
        from core.editor.keyframe_lane import move_keyframe
        param, index, before = self._drag
        index = move_keyframe(
            clip, param, index,
            self._time_at(clip, event.position().x()))
        self._drag = (param, index, before)
        self._selected = (param, index)
        self.update()

    def mouseReleaseEvent(self, event):
        if self._drag is None:
            return
        _param, _index, before = self._drag
        self._drag = None
        after = copy.deepcopy(self.timeline.clips)
        if before != after:
            self.editFinished.emit(before, after, "Keyframe lane edit")
        self.update()

    def _delete(self, clip, hit):
        from core.editor.keyframe_lane import delete_keyframe
        before = copy.deepcopy(self.timeline.clips)
        if delete_keyframe(clip, hit[0], hit[1]):
            self._selected = None
            self.editFinished.emit(
                before, copy.deepcopy(self.timeline.clips),
                "Delete keyframe")
        self.update()

    def keyPressEvent(self, event):
        clip = self._clip()
        if (clip is not None and self._selected is not None
                and event.key() in (Qt.Key_Delete, Qt.Key_Backspace)):
            self._delete(clip, self._selected)
            event.accept()
            return
        super().keyPressEvent(event)


class TimelineCanvas(QWidget):
    selected = Signal(object)
    playheadMoved = Signal(float)
    editFinished = Signal(object, object, str)
    mediaDropped = Signal(str, float, int)
    assetDropped = Signal(str, float, int)
    libraryDropped = Signal(str, float, int)
    trackStateChanged = Signal()
    actionRequested = Signal(str)
    statusMessage = Signal(str)
    trackHeightsChanged = Signal()
    zoomRequested = Signal(float, float)   # factor, cursor x in canvas px
    scrollRequested = Signal(int)          # horizontal scroll delta px

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.timeline = Timeline()
        self.selected_id = None
        self.selected_ids = set()
        self.default_transition = 0.0
        self.playhead = 0.0
        self.zoom = 1.0
        self.snap_enabled = True
        self.clipboard_available = False
        self._drag = None
        self._drag_keyframe = None
        self._before = None
        self._wave_cache = {}
        self._wave_jobs = []
        self._wave_pending = set()
        self._wave_worker = None
        self._media_cache = MediaCache()
        self._still_cache = {}
        self.thumbnails = {}
        self.snap_guide = None
        self.thumb_labels = {}
        self._ghost_rect = None
        self._rename_edit = None
        self._rename_clip = None
        self.track_heights = [TRACK_H] * 4
        self.hide_empty_tracks = True
        self._resize_track = None
        self._multi_origins = {}
        self._transition_drag = None
        self._scrubbing = False
        self._tile_cache = {}
        self._hover_edge = None      # (clip_id, "left"/"right")
        self._select_anchor = None
        self.in_point = None         # in/out range (seconds) or None
        self.out_point = None
        self.linked_selection = True
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumHeight(168)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)

    def _track_top(self, track):
        y = RULER_H
        for index in range(max(0, track)):
            y += self.track_heights[index] + TRACK_GAP
        return y

    def _track_height(self, track):
        return self.track_heights[max(0, min(3, track))]

    def _track_at(self, y):
        for track in range(len(self.track_heights)):
            top = self._track_top(track)
            if top <= y <= top + self.track_heights[track]:
                return track
        return 3

    def set_timeline(self, timeline):
        self.timeline = timeline
        count = max(4, len(self.track_heights),
                    max((clip.track for clip in timeline.clips), default=0) + 1)
        self.track_heights = [
            int(timeline.track_heights.get(
                index, self.track_heights[index]
                if index < len(self.track_heights) else TRACK_H))
            for index in range(count)]
        present = {clip.track for clip in timeline.clips}
        for index in range(count):
            if (self.hide_empty_tracks and index in (1, 3)
                    and index not in present):
                self.track_heights[index] = 0
            elif self.track_heights[index] <= 0:
                self.track_heights[index] = TRACK_H
        self._sync_width()
        self.setMinimumHeight(
            RULER_H + sum(self.track_heights)
            + TRACK_GAP * (len(self.track_heights) - 1) + 8)
        self._sync_thumbnail_labels()
        self.update()

    def set_zoom(self, value):
        # value is percent; 5% fits a 20-minute sequence, 800% is frame work.
        self.zoom = max(0.05, min(8.0, value / 100.0))
        self._sync_width()
        self._sync_thumbnail_labels()
        self.update()

    def _sync_width(self):
        self.setMinimumWidth(
            int(LEFT_GUTTER + max(30, self.timeline.duration + 5) * self.pps))
        # Grow/shrink the widget itself so the scroll area range is exact
        # at every zoom (previously the range never resized on zoom).
        parent = self.parentWidget()
        viewport_w = parent.width() if parent is not None else 0
        self.resize(max(self.minimumWidth(), viewport_w), self.height())

    def time_at_x(self, x):
        return max(0.0, (x - LEFT_GUTTER) / self.pps)

    def x_at_time(self, seconds):
        return LEFT_GUTTER + seconds * self.pps

    def wheelEvent(self, event):
        """Premiere-style: Ctrl+wheel zooms to the cursor, plain wheel
        scrolls the timeline horizontally, Shift+wheel scrolls faster."""
        delta = event.angleDelta().y() or event.angleDelta().x()
        if not delta:
            return
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.25 if delta > 0 else 0.8
            self.zoomRequested.emit(factor, event.position().x())
        else:
            step = 3 if event.modifiers() & Qt.ShiftModifier else 1
            self.scrollRequested.emit(int(-delta / 120 * 90 * step))
        event.accept()

    def set_in_out(self, which, seconds=None):
        value = self.playhead if seconds is None else max(0.0, seconds)
        if which == "in":
            self.in_point = value
            if self.out_point is not None and self.out_point <= value:
                self.out_point = None
        elif which == "out":
            self.out_point = value
            if self.in_point is not None and self.in_point >= value:
                self.in_point = None
        else:
            self.in_point = self.out_point = None
        self.update()

    @property
    def pps(self):
        return PPS * self.zoom

    def _clip_rect(self, clip):
        y = self._track_top(clip.track)
        return QRectF(LEFT_GUTTER + clip.start * self.pps, y,
                      max(8, clip.duration * self.pps),
                      self._track_height(clip.track))

    def _visible_canvas_rect(self):
        parent = self.parentWidget()
        if parent is not None and parent is not self:
            return QRect(
                max(0, -self.x()), max(0, -self.y()),
                max(1, parent.width()), max(1, parent.height()))
        viewport = self.visibleRegion().boundingRect()
        return viewport if not viewport.isNull() else self.rect()

    def _sync_thumbnail_labels(self):
        visible_ids = set()
        viewport = self._visible_canvas_rect()
        for clip in self.timeline.clips:
            if (clip.role == "audio" or clip.media_type == "caption"
                    or clip.track in self.timeline.hidden_tracks):
                continue
            pixmap = None
            if clip.media_type == "image":
                pixmap = QPixmap(clip.source_path)
            else:
                pixmap = self.thumbnails.get(
                    (clip.source_path, round(clip.in_point, 2)))
            if pixmap is None or pixmap.isNull():
                continue
            rect = self._clip_rect(clip)
            if (rect.right() < viewport.left() - 40
                    or rect.left() > viewport.right() + 40):
                continue
            if rect.width() < 46 or len(visible_ids) >= 100:
                # Virtualized: at fit-zoom on a long sequence clips are
                # too narrow for thumbnails; never spawn hundreds of
                # label widgets (paint draws filmstrips instead).
                continue
            label = self.thumb_labels.get(clip.id)
            if label is None:
                label = QLabel(self)
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
                label.setStyleSheet(
                    ('background:' + PAINT["inset"] + '; border:1px solid ' + PAINT["border"] + ';') +
                    " border-radius:3px;")
                self.thumb_labels[clip.id] = label
            height = max(18, int(rect.height()) - 8)
            label.setPixmap(pixmap.scaled(
                38, height, Qt.IgnoreAspectRatio,
                Qt.SmoothTransformation))
            label.setGeometry(
                int(rect.left() + 4), int(rect.top() + 4), 38, height)
            label.show()
            label.raise_()
            visible_ids.add(clip.id)
        for clip_id in list(self.thumb_labels):
            if clip_id not in visible_ids:
                self.thumb_labels.pop(clip_id).deleteLater()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_thumbnail_labels)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._sync_thumbnail_labels)

    def _clip_at(self, point):
        for clip in reversed(self.timeline.clips):
            if clip.track in self.timeline.hidden_tracks:
                continue
            if self._clip_rect(clip).contains(point):
                return clip
        return None

    def _keyframe_at(self, point):
        for clip in reversed(self.timeline.clips):
            if clip.track in self.timeline.hidden_tracks:
                continue
            rect = self._clip_rect(clip)
            if not rect.contains(point):
                continue
            if abs(point.y() - rect.bottom()) > 12:
                continue
            groups = (
                ("volume_keyframes", clip.volume_keyframes),
                ("opacity_keyframes", clip.opacity_keyframes),
                ("position_keyframes", clip.position_keyframes),
                ("scale_keyframes", clip.scale_keyframes),
            )
            for attr, points in groups:
                for index, key in enumerate(points):
                    x = LEFT_GUTTER + (
                        clip.start + float(key.get("time", 0.0))) * self.pps
                    if abs(point.x() - x) <= 5:
                        return clip, attr, index
        return None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(event.rect())
        c = TOKENS["color"][self.theme_name]
        painter.fillRect(self.rect(), QColor(c["bg_base"]))
        painter.setPen(QColor(c["border"]))
        painter.drawLine(0, RULER_H, self.width(), RULER_H)

        track_colors = (TRACK_COLORS["video"], TRACK_COLORS["overlay"],
                        TRACK_COLORS["narration"], TRACK_COLORS["captions"])
        track_icons = ("film", "layers", "music", "captions")
        track_names = ["Video", "Layer", "Audio", "Text"]
        track_codes = ["V1", "O1", "A1", "C1"]
        original_font = painter.font()
        header_font = painter.font()
        header_font.setPixelSize(10)
        painter.setFont(header_font)
        for track in range(len(self.track_heights)):
            if self.track_heights[track] <= 0:
                continue
            color = track_colors[min(track, len(track_colors) - 1)]
            icon_name = track_icons[min(track, len(track_icons) - 1)]
            if track >= 4:
                color = TRACK_COLORS["overlay"]
                icon_name = "layers"
                track_names.append(f"Layer {track - 2}")
                track_codes.append(f"O{track - 2}")
            y = self._track_top(track)
            height = self.track_heights[track]
            painter.fillRect(event.rect().left(), y, event.rect().width(),
                             height, QColor(c["bg_elevated"]))
            painter.fillRect(0, y, LEFT_GUTTER, height, QColor(PAINT["inset"]))
            painter.fillRect(0, y, 3, height, QColor(color))
            painter.drawPixmap(
                8, y + 4, icon_pixmap(icon_name, color, 14))
            painter.setPen(QColor(c["text_primary"]))
            painter.drawText(26, y + 15, track_names[track])
            painter.setPen(QColor(c["text_secondary"]))
            painter.drawText(84, y + 15, track_codes[track])
            painter.setPen(QPen(QColor(PAINT["border"]), 1))
            painter.drawLine(0, y + height, self.width(), y + height)
            muted = track in (self.timeline.muted_tracks if track == 2
                              else self.timeline.hidden_tracks)
            locked = track in self.timeline.locked_tracks
            solo = track in getattr(self.timeline, "solo_tracks", set())
            controls = (
                ("volume" if track == 2 and muted else
                 ("volume-x" if track == 2 else
                  ("eye-off" if muted else "eye")), muted),
                ("lock" if locked else "unlock", locked),
            )
            # Solo "S" toggle left of mute/hide + lock.
            sx = 8
            cy = y + height - 20
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(PAINT["amber"] if solo else PAINT["border"]))
            painter.drawRoundedRect(QRectF(sx, cy, 18, 16), 4, 4)
            painter.setPen(QColor(PAINT["inset"] if solo else c["text_secondary"]))
            painter.drawText(QRectF(sx, cy, 18, 16),
                             Qt.AlignCenter, "S")
            for index, (name, active) in enumerate(controls):
                x = 30 + index * 22
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(c["accent"] if active else PAINT["border"]))
                painter.drawRoundedRect(QRectF(x, cy, 18, 16), 4, 4)
                painter.drawPixmap(
                    x + 3, cy + 2,
                    icon_pixmap(name, PAINT["paper"] if active
                                else c["text_secondary"], 12))

        painter.setFont(original_font)
        if not self.timeline.clips:
            painter.setPen(QColor(c["text_secondary"]))
            font = painter.font()
            font.setPixelSize(13)
            painter.setFont(font)
            painter.drawText(
                QRectF(LEFT_GUTTER + 24, RULER_H + 30,
                       max(200, self.width() - LEFT_GUTTER - 48), 80),
                Qt.AlignCenter,
                "Drop media here or use Add Clip")

        # Ruler with adaptive ticks: frames at high zoom, seconds, then
        # minutes when zoomed out, like Premiere. Only the exposed
        # region is painted.
        painter.setPen(QColor(c["text_secondary"]))
        steps = (1/30, 0.1, 0.5, 1, 5, 10, 30, 60, 300, 600)
        step = next((v for v in steps if v * self.pps >= 72), 600)
        minor = step / 5
        t0 = max(0.0, (event.rect().left() - LEFT_GUTTER) / self.pps)
        t1 = (event.rect().right() - LEFT_GUTTER) / self.pps
        tick = int(t0 / minor) * minor
        ruler_font = painter.font(); ruler_font.setPixelSize(10)
        painter.setFont(ruler_font)
        while tick <= t1:
            x = LEFT_GUTTER + tick * self.pps
            major = abs(tick / step - round(tick / step)) < 1e-6
            painter.drawLine(int(x), RULER_H - (9 if major else 4),
                             int(x), RULER_H)
            if major:
                if step < 1:
                    label = f"{tick:.1f}s"
                elif tick < 60:
                    label = f"{int(round(tick))}s"
                else:
                    label = f"{int(tick)//60}:{int(round(tick))%60:02d}"
                painter.drawText(int(x) + 3, 14, label)
            tick += minor
        # In/out range highlight across ruler + tracks.
        if self.in_point is not None or self.out_point is not None:
            rx0 = self.x_at_time(self.in_point or 0.0)
            rx1 = self.x_at_time(
                self.out_point if self.out_point is not None
                else self.timeline.duration)
            painter.fillRect(QRectF(rx0, 0, max(2, rx1 - rx0), RULER_H),
                             QColor(124, 92, 255, 90))
            painter.fillRect(QRectF(rx0, RULER_H, max(2, rx1 - rx0),
                                    self.height() - RULER_H),
                             QColor(124, 92, 255, 26))

        viewport = event.rect().adjusted(-60, 0, 60, 0)
        for marker in self.timeline.markers:
            x = LEFT_GUTTER + float(marker.get("time", 0.0)) * self.pps
            if x < viewport.left() - 20 or x > viewport.right() + 20:
                continue
            color = QColor(marker.get("color", PAINT["caption_hi"]))
            painter.setPen(QPen(color, 1, Qt.DashLine))
            painter.drawLine(int(x), RULER_H,
                             int(x), self.height())
            painter.setPen(QPen(color, 1))
            painter.setBrush(color)
            painter.drawPolygon(QPolygon([
                QPoint(int(x) - 5, RULER_H - 10),
                QPoint(int(x) + 5, RULER_H - 10),
                QPoint(int(x), RULER_H),
            ]))
            painter.setBrush(Qt.NoBrush)

        for clip in self.timeline.clips:
            if clip.track in self.timeline.hidden_tracks:
                continue
            rect = self._clip_rect(clip)
            if (rect.right() < viewport.left() - 40
                    or rect.left() > viewport.right() + 40):
                continue
            selected = clip.id in self.selected_ids
            _identity = (TRACK_COLORS["video"], TRACK_COLORS["overlay"],
                         TRACK_COLORS["narration"], TRACK_COLORS["captions"])
            base_color = QColor(_identity[min(clip.track, 3)]).darker(135)
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, base_color.lighter(125))
            gradient.setColorAt(1.0, base_color.darker(145))
            painter.setBrush(gradient)
            painter.setPen(QPen(QColor(get_tokens(self.theme_name)["accent_text"] if selected else c["border"]),
                                2 if selected else 1))
            painter.drawRoundedRect(rect, 4, 4)
            painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 3),
                             QColor(_identity[min(clip.track, 3)]))
            if clip.role == "audio":
                self._paint_waveform(painter, clip, rect)
            text_left = rect.left() + 8
            if clip.role != "audio" and clip.media_type == "image":
                thumb = self._still_cache.get(clip.source_path)
                if thumb is None:
                    thumb = QPixmap(clip.source_path)
                    self._still_cache[clip.source_path] = thumb
                if not thumb.isNull():
                    self._paint_filmstrip(painter, thumb, rect)
                    text_left = rect.left() + 46
            elif clip.role != "audio" and clip.media_type == "video":
                thumb = self.thumbnails.get(
                    (clip.source_path, round(clip.in_point, 2)))
                if thumb is not None and not thumb.isNull():
                    self._paint_filmstrip(painter, thumb, rect)
                else:
                    tile = QRectF(rect.left() + 4, rect.top() + 5, 34,
                                  rect.height() - 10)
                    painter.setBrush(QColor(PAINT["inset"]))
                    painter.setPen(QPen(QColor(PAINT["border"]), 1))
                    painter.drawRoundedRect(tile, 3, 3)
                    painter.drawPixmap(
                        int(tile.center().x()) - 7,
                        int(tile.center().y()) - 7,
                        icon_pixmap("film", PAINT["accent_text"], 14))
                text_left = rect.left() + 46
            label_text = (clip.text if clip.role == "caption" else
                          (clip.name or os.path.basename(clip.source_path)))
            if rect.width() > 54:
                badge = QRectF(
                    text_left - 3, rect.top() + 4,
                    min(rect.width() - (text_left - rect.left()) - 5, 220), 20)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(11, 13, 20, 190))
                painter.drawRoundedRect(badge, 3, 3)
            font = painter.font()
            font.setPixelSize(11)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(PAINT["paper"]))
            painter.drawText(
                QRectF(text_left, rect.top() + 4,
                       rect.width() - (text_left - rect.left()) - 6, 20),
                Qt.AlignLeft | Qt.AlignVCenter, label_text)
            painter.setPen(QColor(PAINT["text"]))
            painter.drawText(
                QRectF(text_left, rect.bottom() - 18,
                       rect.width() - (text_left - rect.left()) - 6, 14),
                Qt.AlignLeft | Qt.AlignVCenter,
                f"{clip.duration:.1f}s"
                + (f"  {clip.speed:g}x" if abs(clip.speed - 1.0) > 0.01 else "")
                + ("  CC" if clip.role == "caption" else "")
                + ("  ADJ" if clip.role == "adjustment" else "")
                + ("  COMPOUND" if clip.media_type == "sequence"
                   else ""))
            handle_color = QColor(255, 255, 255, 210 if selected else 110)
            painter.fillRect(QRectF(rect.left(), rect.top(), 4, rect.height()),
                             handle_color)
            painter.fillRect(QRectF(rect.right() - 4, rect.top(), 4, rect.height()),
                             handle_color)
            # keyframe markers
            marker_sets = (
                (clip.volume_keyframes, QColor(PAINT["caption_hi"])),
                (clip.opacity_keyframes, QColor(PAINT["teal"])),
                (clip.position_keyframes, QColor(PAINT["danger"])),
                (clip.scale_keyframes, QColor(PAINT["muted"])),
            )
            for points, color in marker_sets:
                painter.setBrush(color)
                painter.setPen(Qt.NoPen)
                for key in points:
                    x = LEFT_GUTTER + (clip.start + float(key.get("time", 0.0))) * self.pps
                    painter.drawEllipse(QPoint(int(x), int(rect.bottom() - 5)), 3, 3)
            transition = (clip.transition if clip.transition is not None
                          else self.default_transition)
            if clip.track == 0 and transition and clip.start > 0:
                x = LEFT_GUTTER + clip.start * self.pps
                painter.setPen(QPen(QColor(PAINT["amber"]), 2))
                painter.drawLine(int(x), int(rect.top()), int(x),
                                 int(rect.bottom()))
                painter.setBrush(QColor(PAINT["amber"]))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPoint(int(x), int(rect.top() + 5)), 3, 3)
                handle_x = x + 8 + transition * self.pps
                painter.setPen(QPen(QColor(PAINT["inset"]), 1))
                painter.setBrush(QColor(PAINT["amber"]))
                painter.drawPolygon([
                    QPoint(int(handle_x), int(rect.center().y()) - 5),
                    QPoint(int(handle_x) + 5, int(rect.center().y())),
                    QPoint(int(handle_x), int(rect.center().y()) + 5),
                    QPoint(int(handle_x) - 5, int(rect.center().y())),
                ])

        if self._hover_edge is not None and self._drag is None:
            hover_clip = self.timeline.find(self._hover_edge[0])
            if hover_clip is not None:
                hr = self._clip_rect(hover_clip)
                hx = hr.left() if self._hover_edge[1] == "left" else hr.right()
                painter.fillRect(QRectF(hx - 2, hr.top(), 4, hr.height()),
                                 QColor(PAINT["cyan"]))
        if self._ghost_rect is not None:
            painter.setBrush(QColor(124, 92, 255, 38))
            painter.setPen(QPen(QColor(167, 139, 250, 180), 1,
                                Qt.DashLine))
            painter.drawRoundedRect(self._ghost_rect, 4, 4)
        if self.snap_guide is not None:
            sx = LEFT_GUTTER + self.snap_guide * self.pps
            painter.setPen(QPen(QColor(PAINT["cyan"]), 1, Qt.DashLine))
            painter.drawLine(int(sx), 0, int(sx), self.height())

        x = LEFT_GUTTER + self.playhead * self.pps
        painter.setPen(QPen(QColor(c["accent"]), 2))
        painter.drawLine(int(x), 0, int(x), self.height())
        painter.setBrush(QColor(c["accent"]))
        painter.drawPolygon([
            QPoint(int(x), 0), QPoint(int(x) - 6, 0),
            QPoint(int(x) - 6, 8), QPoint(int(x), 14)])

    def contextMenuEvent(self, event):
        point = event.pos()
        clip = self._clip_at(point)
        menu = QMenu(self)
        if clip is not None:
            if clip.id not in self.selected_ids:
                self.selected_id = clip.id
                self.selected_ids = {clip.id}
            self.selected.emit(clip)
            self.update()
            menu.addAction(
                "Split at Playhead",
                lambda: self.actionRequested.emit("split"))
            menu.addAction(
                "Rename Clip", lambda: self.begin_rename(clip))
            menu.addSeparator()
            menu.addAction(
                "Copy", lambda: self.actionRequested.emit("copy"))
            menu.addAction(
                "Duplicate", lambda: self.actionRequested.emit("duplicate"))
            menu.addSeparator()
            menu.addAction(
                "Ripple Delete",
                lambda: self.actionRequested.emit("ripple_delete"))
            menu.addAction(
                "Delete", lambda: self.actionRequested.emit("delete_selected"))
            if clip.role in ("video", "audio"):
                speed_menu = menu.addMenu("Speed")
                for value in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
                    action = speed_menu.addAction(f"{value:g}x")
                    action.setCheckable(True)
                    action.setChecked(abs(clip.speed - value) < 0.01)
                    action.triggered.connect(
                        lambda checked=False, v=value:
                        self.actionRequested.emit(f"speed:{v}"))
            if clip.role == "video":
                menu.addSeparator()
                menu.addAction(
                    "Edit Effects",
                    lambda: self.actionRequested.emit("effects"))
                menu.addAction(
                    "Effects Library...",
                    lambda: self.actionRequested.emit(
                        "open_library:effect"))
                transition_menu = menu.addMenu("Transition")
                for label, style in (
                        ("Fade", "fade"), ("Wipe Left", "wipeleft"),
                        ("Wipe Right", "wiperight"),
                        ("Slide Left", "slideleft"),
                        ("Circle Open", "circleopen")):
                    transition_menu.addAction(
                        label,
                        lambda checked=False, st=style:
                        self.actionRequested.emit(
                            f"transition_style:{st}"))
                transition_menu.addSeparator()
                transition_menu.addAction(
                    "Transitions Library...",
                    lambda: self.actionRequested.emit(
                        "open_library:transition"))
                transition_menu.addAction(
                    "Transition Duration...",
                    lambda: self.actionRequested.emit("transition"))
            menu.addSeparator()
            menu.addAction(
                "Add Adjustment Layer",
                lambda: self.actionRequested.emit("add_adjustment"))
            if clip.media_type == "sequence" and clip.sequence_id:
                menu.addAction(
                    "Expand Compound Clip",
                    lambda: self.actionRequested.emit("compound_expand"))
                menu.addAction(
                    "Open Compound Clip",
                    lambda: self.actionRequested.emit("compound_open"))
            else:
                menu.addAction(
                    "Create Compound Clip",
                    lambda: self.actionRequested.emit("compound_create"))
        else:
            if point.x() < LEFT_GUTTER and point.y() > RULER_H:
                track = self._track_at(point.y())
                if track == 2:
                    menu.addAction(
                        "Unmute Audio" if 2 in self.timeline.muted_tracks
                        else "Mute Audio",
                        lambda: self._toggle_track_audio(2))
                else:
                    menu.addAction(
                        "Show Track" if track in self.timeline.hidden_tracks
                        else "Hide Track",
                        lambda: self._toggle_track_visibility(track))
                menu.addAction(
                    "Unlock Track" if track in self.timeline.locked_tracks
                    else "Lock Track",
                    lambda: self._toggle_track_lock(track))
                if track in (0, 1):
                    menu.addSeparator()
                    if track > 0:
                        menu.addAction(
                            "Move Track Up",
                            lambda t=track: self.actionRequested.emit(
                                f"move_track:{t}:-1"))
                    if track < 1:
                        menu.addAction(
                            "Move Track Down",
                            lambda t=track: self.actionRequested.emit(
                                f"move_track:{t}:1"))
            else:
                self._set_playhead(point.x())
                menu.addAction(
                    "Move Playhead Here",
                    lambda: self._set_playhead(point.x()))
                menu.addAction(
                    "Add Marker", lambda: self.actionRequested.emit("add_marker"))
                menu.addAction(
                    "Close Gap Here",
                    lambda: self.actionRequested.emit("close_gap"))
                marker = self._marker_at(point)
                if marker is not None:
                    menu.addAction(
                        f"Delete Marker ------{marker.get('name', 'Marker')}-----",
                        lambda: self.actionRequested.emit("delete_marker"))
                menu.addAction(
                    "Add Adjustment Layer Here",
                    lambda: self.actionRequested.emit("add_adjustment"))
                menu.addSeparator()
                paste = menu.addAction(
                    "Paste", lambda: self.actionRequested.emit("paste"))
                paste.setEnabled(bool(self.clipboard_available))
                if not self.clipboard_available:
                    paste.setToolTip("Copy a clip first")
                menu.addAction(
                    "Zoom to Fit",
                    lambda: self.actionRequested.emit("zoom_fit"))
        menu.exec(event.globalPos())

    def _marker_at(self, point):
        if not self.timeline.markers:
            return None
        for marker in self.timeline.markers:
            marker_x = LEFT_GUTTER + float(marker.get("time", 0.0)) * self.pps
            if abs(marker_x - point.x()) <= 8:
                return marker
        return None

    def _set_playhead(self, x):
        seconds = max(0.0, (x - LEFT_GUTTER) / self.pps)
        duration = max(0.0, float(self.timeline.duration or 0.0))
        if duration > 0:
            seconds = min(duration, seconds)
        self.playhead = seconds
        self.playheadMoved.emit(self.playhead)
        self.update()

    def _toggle_track_audio(self, track):
        self.timeline.muted_tracks ^= {track}
        self.trackStateChanged.emit()
        self.update()

    def _toggle_track_visibility(self, track):
        self.timeline.hidden_tracks ^= {track}
        self.trackStateChanged.emit()
        self.update()

    def _toggle_track_lock(self, track):
        self.timeline.locked_tracks ^= {track}
        self.trackStateChanged.emit()
        self.update()

    def begin_rename(self, clip):
        if self._rename_edit is not None:
            self._rename_edit.deleteLater()
        rect = self._clip_rect(clip)
        editor = QLineEdit(self)
        editor.setText(clip.name or os.path.basename(clip.source_path))
        editor.setGeometry(
            int(rect.left() + 8), int(rect.top() + 5),
            max(100, int(rect.width()) - 16), 24)
        editor.setStyleSheet(
            ('QLineEdit { background:' + PAINT["inset"] + '; color:#fff;') +
            (' border:1px solid ' + PAINT["accent"] + '; border-radius:4px;') +
            " padding:2px 6px; }")
        editor.selectAll()
        editor.show()
        editor.setFocus()
        self._rename_edit = editor
        self._rename_clip = clip
        editor.returnPressed.connect(self.finish_rename)
        editor.editingFinished.connect(self.finish_rename)

    def finish_rename(self):
        editor = self._rename_edit
        clip = self._rename_clip
        if editor is None or clip is None:
            return
        self._rename_edit = None
        self._rename_clip = None
        new_name = editor.text().strip()
        editor.hide()
        editor.deleteLater()
        if new_name and new_name != clip.name:
            before = copy.deepcopy(self.timeline.clips)
            clip.name = new_name
            after = copy.deepcopy(self.timeline.clips)
            self.editFinished.emit(before, after, "Rename clip")
        self.update()

    def mouseDoubleClickEvent(self, event):
        clip = self._clip_at(event.position())
        if clip is not None and clip.track not in self.timeline.locked_tracks:
            self.selected_id = clip.id
            self.selected.emit(clip)
            self.begin_rename(clip)
            return
        super().mouseDoubleClickEvent(event)

    def _paint_filmstrip(self, painter, pixmap, rect):
        if pixmap is None or pixmap.isNull():
            return
        tile_w = 38
        step = tile_w + 2
        top = int(rect.top() + 4)
        height = max(20, int(rect.height()) - 8)
        # One cached scaled tile per source+height; previously every tile
        # was re-scaled on every repaint (~720 scales for a 10-min clip).
        key = (pixmap.cacheKey(), height)
        tile = self._tile_cache.get(key)
        if tile is None:
            if len(self._tile_cache) > 256:
                self._tile_cache.clear()
            tile = pixmap.scaled(
                tile_w, height, Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation)
            self._tile_cache[key] = tile
        clip_rect = painter.clipRegion().boundingRect()
        painter.save()
        painter.setClipRect(rect.adjusted(4, 4, -4, -4))
        # Start at the first tile intersecting the exposed region.
        start_x = int(rect.left() + 4)
        if clip_rect.left() > start_x:
            skip = int((clip_rect.left() - start_x) // step)
            start_x += skip * step
        x = start_x
        right = min(int(rect.right() - 4), clip_rect.right() + step)
        painter.setPen(QPen(QColor(PAINT["inset"]), 1))
        while x + tile_w <= int(rect.right() - 4) and x < right:
            painter.drawPixmap(x, top, tile)
            painter.drawRect(x, top, tile_w, height)
            x += step
        painter.restore()

    def _paint_waveform(self, painter, clip, rect):
        # Bucket widths so zooming reuses peaks instead of re-decoding.
        bucket = max(32, int(rect.width()) // 32 * 32)
        key = (clip.source_path, bucket)
        peaks = self._wave_cache.get(key)
        if peaks is None:
            self._request_waveform(clip, bucket)
            return
        if not peaks:
            return
        painter.setPen(QPen(QColor(PAINT["text"]), 1.2))
        center = rect.center().y()
        clip_rect = painter.clipRegion().boundingRect()
        first = max(0, int(clip_rect.left() - rect.left()) - 2)
        last = min(int(rect.width()),
                   int(clip_rect.right() - rect.left()) + 2)
        for index in range(first, max(first, last)):
            peak_index = int(index / max(1.0, rect.width()) * len(peaks))
            if peak_index >= len(peaks):
                break
            peak = peaks[peak_index]
            x = rect.left() + index
            half = max(1, peak * rect.height() * 0.35)
            painter.drawLine(int(x), int(center - half), int(x), int(center + half))

    def _request_waveform(self, clip, width):
        key = (clip.source_path, int(width))
        if key in self._wave_pending:
            return
        self._wave_pending.add(key)
        self._wave_jobs.append(
            (clip.source_path, int(width), clip.in_point, clip.duration))
        self._pump_waveforms()

    def _pump_waveforms(self):
        if self._wave_worker is not None or not self._wave_jobs:
            return
        batch = self._wave_jobs
        self._wave_jobs = []
        worker = WaveformWorker(batch, self)
        worker.ready.connect(self._waveform_ready)
        worker.finished.connect(self._waveform_finished)
        self._wave_worker = worker
        worker.start()

    def _waveform_ready(self, path, width, start, duration, peaks):
        self._wave_cache[(path, int(width))] = peaks
        self._wave_pending.discard((path, int(width)))
        self.update()

    def _waveform_finished(self):
        worker = self._wave_worker
        self._wave_worker = None
        if worker is not None:
            worker.deleteLater()
        if self._wave_jobs:
            self._pump_waveforms()

    def _snap(self, seconds: float, clip=None):
        if not self.snap_enabled:
            self.snap_guide = None
            return seconds
        candidates = [0.0, self.playhead]
        candidates.extend(self.timeline.snap_candidates(
            exclude_ids={clip.id} if clip is not None else ()))
        for value in (self.in_point, self.out_point):
            if value is not None:
                candidates.append(value)
        threshold = 8.0 / max(1.0, self.pps)
        nearest = min(candidates, key=lambda value: abs(value - seconds))
        if abs(nearest - seconds) <= threshold:
            self.snap_guide = nearest
            return nearest
        self.snap_guide = None
        return seconds

    def dragEnterEvent(self, event):
        if (event.mimeData().hasFormat("application/x-anime-ai-library")
                or event.mimeData().hasFormat(
                    "application/x-anime-ai-asset")
                or event.mimeData().hasUrls()
                or event.mimeData().hasText()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasFormat("application/x-anime-ai-library"):
            try:
                payload = bytes(event.mimeData().data(
                    "application/x-anime-ai-library")).decode("utf-8")
                start = self._snap(max(
                    0.0, (event.position().x() - LEFT_GUTTER) / self.pps))
                self.libraryDropped.emit(
                    payload, start,
                    self._track_at(event.position().y()))
                event.acceptProposedAction()
            except Exception:
                event.ignore()
            return
        if event.mimeData().hasFormat("application/x-anime-ai-asset"):
            try:
                import json
                payload = json.loads(bytes(event.mimeData().data(
                    "application/x-anime-ai-asset")).decode("utf-8"))
                start = self._snap(max(
                    0.0, (event.position().x() - LEFT_GUTTER) / self.pps))
                self.assetDropped.emit(
                    str(payload.get("id", "")), start,
                    self._track_at(event.position().y()))
                event.acceptProposedAction()
            except Exception:
                event.ignore()
            return
        path = ""
        if event.mimeData().hasUrls():
            path = event.mimeData().urls()[0].toLocalFile()
        if not path:
            path = event.mimeData().text()
        if not path or not os.path.exists(path):
            event.ignore()
            return
        start = self._snap(max(0.0, (event.position().x() - LEFT_GUTTER) / self.pps))
        track = self._track_at(event.position().y())
        self.mediaDropped.emit(path, start, track)
        event.acceptProposedAction()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        point = event.position()
        if point.y() <= RULER_H:
            self._scrubbing = True
            self.setCursor(Qt.SizeHorCursor)
            self._set_playhead(point.x())
            return
        for track in range(len(self.track_heights)):
            bottom = self._track_top(track) + self.track_heights[track]
            if abs(point.y() - bottom) <= 4:
                self._resize_track = (
                    track, point.y(), self.track_heights[track])
                self.setCursor(Qt.SizeVerCursor)
                return
        if point.x() < LEFT_GUTTER:
            track = self._track_at(point.y())
            if 8 <= point.x() <= 26:
                self.timeline.solo_tracks ^= {track}
                self.trackStateChanged.emit()
                self.update()
                return
            if 30 <= point.x() <= 48:
                if track == 2:
                    self.timeline.muted_tracks ^= {2}
                else:
                    self.timeline.hidden_tracks ^= {track}
                self.trackStateChanged.emit()
                self.update()
                return
            if 52 <= point.x() <= 70:
                self.timeline.locked_tracks ^= {track}
                self.trackStateChanged.emit()
                self.update()
                return
        clip = self._clip_at(point)
        if clip is None:
            self._scrubbing = True
            self.setCursor(Qt.SizeHorCursor)
            self._set_playhead(point.x())
            self.selected_id = None
            self.selected_ids.clear()
            self.selected.emit(None)
            self.update()
            return
        mods = event.modifiers()
        if mods & Qt.ShiftModifier and self._select_anchor is not None:
            # Range select on the same track between anchor and click.
            anchor = self.timeline.find(self._select_anchor)
            if anchor is not None and anchor.track == clip.track:
                lo, hi = sorted((anchor.start, clip.start))
                self.selected_ids = {
                    item.id for item in self.timeline.clips
                    if item.track == clip.track
                    and lo - 1e-9 <= item.start <= hi + 1e-9}
                self.selected_id = clip.id
            else:
                self.selected_ids = {clip.id}
                self.selected_id = clip.id
        elif mods & (Qt.ControlModifier | Qt.MetaModifier):
            if clip.id in self.selected_ids:
                self.selected_ids.discard(clip.id)
            else:
                self.selected_ids.add(clip.id)
            self.selected_id = clip.id if clip.id in self.selected_ids else (
                next(iter(self.selected_ids)) if self.selected_ids else None)
            self._select_anchor = clip.id
        else:
            self.selected_id = clip.id
            self._select_anchor = clip.id
            if clip.id not in self.selected_ids:
                self.selected_ids = {clip.id}
                if self.linked_selection and clip.track == 0:
                    # Linked selection: narration + captions that belong
                    # to this scene move/delete with it, Premiere-style.
                    for item in self.timeline.clips:
                        if (item.role in ("audio", "caption")
                                and item.start < clip.end
                                and clip.start < item.end
                                and abs(item.start - clip.start) < 0.6):
                            self.selected_ids.add(item.id)
        self.selected.emit(clip)
        if clip.track in self.timeline.locked_tracks:
            self.update()
            return
        rect = self._clip_rect(clip)
        hit = self._keyframe_at(point)
        if hit is not None:
            self._before = copy.deepcopy(self.timeline.clips)
            self._drag_keyframe = (hit[0], hit[1], hit[2], point.x())
            self._drag = None
            self.update()
            return
        self._before = copy.deepcopy(self.timeline.clips)
        self._ghost_rect = QRectF(rect)
        transition = (clip.transition if clip.transition is not None
                      else self.default_transition)
        transition_x = rect.left() + 8 + transition * self.pps
        if (clip.track == 0 and clip.start > 0
                and abs(point.x() - transition_x) <= 7):
            self._transition_drag = (
                clip, point.x(),
                transition if transition else 0.5)
            self._drag = None
            self.setCursor(Qt.SizeHorCursor)
            return
        if clip.id in self.selected_ids and len(self.selected_ids) > 1:
            self._multi_origins = {
                item.id: item.start for item in self.timeline.clips
                if item.id in self.selected_ids
                and item.track not in self.timeline.locked_tracks}
            self._drag = ("multi", clip, point.x())
        elif abs(point.x() - rect.left()) < 8:
            self._drag = ("trim-left", clip, point.x())
        elif abs(point.x() - rect.right()) < 8:
            self._drag = ("trim-right", clip, point.x())
        else:
            self._drag = ("move", clip, point.x())
        self.update()

    def mouseMoveEvent(self, event):
        if self._scrubbing:
            self._set_playhead(event.position().x())
            return
        if self._resize_track is not None:
            track, start_y, start_height = self._resize_track
            new_height = max(
                32, min(180, start_height + event.position().y() - start_y))
            self.track_heights[track] = int(new_height)
            self.setMinimumHeight(
                RULER_H + sum(self.track_heights) + TRACK_GAP * 3 + 8)
            self._sync_thumbnail_labels()
            self.update()
            return
        if self._transition_drag is not None:
            clip, start_x, start_duration = self._transition_drag
            delta = (event.position().x() - start_x) / self.pps
            clip.transition = round(
                max(0.05, min(3.0, clip.duration * 0.45,
                               start_duration + delta)), 2)
            clip.transition_style = clip.transition_style or "fade"
            self.update()
            return
        if self._drag_keyframe is not None:
            clip, attr, index, original_x = self._drag_keyframe
            points = getattr(clip, attr)
            if index < len(points):
                time_value = (event.position().x() - LEFT_GUTTER) / self.pps
                time_value -= clip.start
                points[index]["time"] = round(
                    max(0.0, min(clip.duration, time_value)), 3)
                self.update()
            return
        if self._drag is None:
            self._update_hover(event.position())
            return
        mode, clip, original_x = self._drag
        delta = (event.position().x() - original_x) / self.pps
        if mode == "multi":
            primary_origin = self._multi_origins.get(clip.id, clip.start)
            snapped = self._snap(primary_origin + delta, clip)
            actual = snapped - primary_origin
            for item in self.timeline.clips:
                if item.id in self._multi_origins:
                    item.start = max(
                        0.0, self._multi_origins[item.id] + actual)
            self._ghost_rect = QRectF(self._clip_rect(clip))
            self._drag = (mode, clip, event.position().x())
        elif mode == "move":
            clip.start = self._snap(max(0.0, clip.start + delta), clip)
            track = self._track_at(event.position().y())
            clip.track = Timeline.allowed_track(clip, track)
            self._ghost_rect = QRectF(self._clip_rect(clip))
            self._drag = (mode, clip, event.position().x())
        elif mode == "trim-left":
            target = self._snap(clip.start + delta, clip)
            if event.modifiers() & Qt.ShiftModifier:
                self.timeline.ripple_trim(clip.id, start=target)
            else:
                clip.trim_start(target)
            self._ghost_rect = QRectF(self._clip_rect(clip))
            self._drag = (mode, clip, event.position().x())
        else:
            target = self._snap(clip.end + delta, clip)
            if event.modifiers() & Qt.ShiftModifier:
                self.timeline.ripple_trim(clip.id, end=target)
            else:
                clip.trim_end(target)
            self._ghost_rect = QRectF(self._clip_rect(clip))
            self._drag = (mode, clip, event.position().x())
        self.update()

    def _update_hover(self, point):
        clip = self._clip_at(point) if point.y() > RULER_H else None
        edge = None
        if clip is not None:
            rect = self._clip_rect(clip)
            if abs(point.x() - rect.left()) < 8:
                edge = (clip.id, "left")
            elif abs(point.x() - rect.right()) < 8:
                edge = (clip.id, "right")
        if edge != self._hover_edge:
            self._hover_edge = edge
            self.update()
        if edge is not None:
            self.setCursor(Qt.SizeHorCursor)
        elif clip is not None:
            self.setCursor(Qt.OpenHandCursor)
        elif point.y() <= RULER_H:
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.unsetCursor()

    def leaveEvent(self, event):
        self._hover_edge = None
        self.unsetCursor()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._scrubbing:
            self._scrubbing = False
            self.unsetCursor()
            self.update()
            return
        if self._transition_drag is not None:
            before = self._before
            after = copy.deepcopy(self.timeline.clips)
            self._transition_drag = None
            self._before = None
            self.unsetCursor()
            if before and before != after:
                self.editFinished.emit(
                    before, after, "Transition duration")
            self.update()
            return
        if self._resize_track is not None:
            self._resize_track = None
            self.unsetCursor()
            self.trackHeightsChanged.emit()
            self.update()
            return
        if self._drag_keyframe is not None:
            before = self._before
            after = copy.deepcopy(self.timeline.clips)
            self._drag_keyframe = None
            self._before = None
            self.snap_guide = None
            if before and before != after:
                self.editFinished.emit(before, after, "Move keyframe")
            return
        if self._drag is None:
            return
        before = self._before
        after = copy.deepcopy(self.timeline.clips)
        # Reject same-track overlaps for visual clips.
        for clip in self.timeline.clips:
            if clip.role != "audio" and self.timeline.overlap_for(clip) is not None:
                if before:
                    self.timeline.clips = copy.deepcopy(before)
                    after = copy.deepcopy(before)
                break
        self._drag = None
        self._before = None
        self._ghost_rect = None
        self.snap_guide = None
        self._multi_origins = {}
        self._sync_thumbnail_labels()
        if before and before != after:
            self.editFinished.emit(before, after, "Edit clip")


class TimelineEditorView(QWidget):
    timelineApplied = Signal()
    exportRequested = Signal()
    projectOpenRequested = Signal(str, float)

    def __init__(self, project=None, project_path=None, theme="dark",
                 parent=None, embedded=False):
        super().__init__(parent)
        self.embedded = embedded
        if project is None:
            from core.project import Project
            project = Project(name="Untitled")
        self.project = project
        self.project_path = project_path
        self.theme_name = theme
        self.timeline = Timeline()
        self.undo_stack = UndoStack()
        self.sequence_store = {}
        self.active_sequence_id = "seq1"
        self._sequence_counter = 1
        self.selected_id = None
        self.is_playing = False
        self.loop_enabled = False
        self._extractor = None
        self._render_worker = None
        self._agent_dock = None
        self._export_queue = []
        self._review_link_server = None
        self._wasm_plugins = {}
        self._wasm_param_schemas = {}
        self._sequence_jobs = []
        self._track_worker = None
        self._sync_worker = None
        self._track_pick_active = False
        self._stream_worker = None
        self._stream_clip_id = None
        self._stream_start = 0.0
        self._stream_end = 0.0
        self._stream_disabled = False
        self._overlay_images = {}
        self._peak_cache = {}
        self._peak_pending = set()
        self._peak_lock = threading.Lock()
        self._meter_values = {}
        self._preview_timeline_cache = None
        self._preset_sync_mtime = None
        self._preset_sync_timer = QTimer(self)
        self._preset_sync_timer.timeout.connect(self._poll_preset_sync)
        self._preset_watcher = QFileSystemWatcher(self)
        self._preset_watcher.fileChanged.connect(
            self._on_preset_file_changed)
        self._preset_watcher.directoryChanged.connect(
            self._on_preset_file_changed)
        self._batch_retry_limit = 0
        self._batch_retry_index = 0
        self._batch_continue = False
        self._proxy_worker = None
        self._thumb_worker = None
        self._preview_worker = None
        self._preview_video = None
        self._preview_audio_wav = None
        self._preview_dirty = True
        self._preview_fingerprint = None
        self._play_after_preview = False
        self._sound = None
        self._audition_temp = None
        self._segments_fingerprint = None
        from core.playback import PlaybackEngine
        self._playback_engine = PlaybackEngine()
        self._play_clock = self._playback_engine.clock
        self._play_start = 0.0
        self._play_end = 0.0
        self._play_rate = 1.0
        self._play_direction = 1
        self._audio_worker = None
        self._preview_audio_temp = None
        self._preview_sound = None
        self._audio_sink = None
        self._audio_buffer = None
        self._audio_clock = False
        self._clipboard = None
        self._frame_cache = {}
        self._image_cache = {}
        self._prefetch_frames = {}
        self._prefetch_worker = None
        self._pending_frame_key = None
        self._dropped_frames = 0
        self._last_playback_tick = None
        self._dirty = False
        self._autosave_count = 0
        self._autosave_failures = 0
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(max(1, int(
            self.project.settings.get("autosave_interval_s", 1) or 1))
            * 1000)
        self._autosave_timer.timeout.connect(self.autosave)
        self._autosave_timer.start()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.on_playback_tick)
        self.init_ui()
        from PySide6.QtWidgets import QLayout
        self.layout().setSizeConstraint(QLayout.SetNoConstraint)
        self.setMinimumSize(0, 0)
        self._apply_responsive_layout(force_compact=True)
        if project is not None:
            self.set_project(project)

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(8)

        self.setObjectName("assembleRoot")
        self.setStyleSheet(
            ('QWidget#assembleRoot { background:' + PAINT["inset"] + '; }') +
            ('QFrame#assemblePanel { background:' + PAINT["panel"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:10px; }') +
            ('QFrame#assemblePanel QLabel { color:' + PAINT["text"] + '; }') +
            "QLabel#assembleTitle { font-size:16px; font-weight:700;" +
            (' letter-spacing:1px; color:' + PAINT["text"] + '; }') +
            "QLabel#panelTitle { font-size:12px; font-weight:700;" +
            (' letter-spacing:1px; color:' + PAINT["muted"] + '; }') +
            ('QLabel#assembleHint { color:' + PAINT["muted"] + '; font-size:13px; }') +
            ('QLabel#formatBadge { color:' + PAINT["text"] + '; background:' + PAINT["raised"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:9px;') +
            " padding:2px 8px; font-size:11px; font-weight:600; }" +
            ('QLabel#projectBadge { color:' + PAINT["text"] + '; background:' + PAINT["card"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:9px;') +
            " padding:3px 10px; font-size:12px; font-weight:600; }" +
            ('QLabel#saveBadge { color:' + PAINT["teal"] + '; font-size:12px;') +
            " font-weight:600; padding:2px 4px; }" +
            ('QPushButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:6px;') +
            " padding:6px 11px; font-size:12px; min-height:20px; }" +
            ('QPushButton:hover { background:' + PAINT["raised"] + '; border-color:' + PAINT["border_strong"] + '; }') +
            ('QPushButton:pressed { background:' + PAINT["card"] + '; }') +
            "QPushButton:focus, QToolButton:focus, QComboBox:focus," +
            (' QLineEdit:focus, QSlider:focus { border:2px solid ' + PAINT["accent_text"] + ';') +
            " outline:none; }" +
            ('QToolButton { background:' + PAINT["card"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:6px;') +
            " padding:6px 11px; }" +
            ('QToolButton:hover { background:' + PAINT["border"] + '; }') +
            ('QComboBox { background:' + PAINT["panel"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border_strong"] + '; border-radius:5px; padding:4px 8px; }') +
            ('QLineEdit#mediaSearch { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:5px;') +
            " padding:5px 8px; }"
            "QTabBar { background:transparent; }" +
            ('QTabBar::tab { background:transparent; color:' + PAINT["faint"] + ';') +
            " padding:5px 9px; border-bottom:2px solid transparent; }" +
            ('QTabBar::tab:selected { color:' + PAINT["text"] + ';') +
            (' border-bottom:2px solid ' + PAINT["accent"] + '; }') +
            ('QTabBar::tab:hover { color:' + PAINT["text"] + '; }') +
            ('QListWidget#mediaBin { background:' + PAINT["inset"] + '; color:' + PAINT["text"] + ';') +
            " border:none; border-radius:6px; }"
            "QListWidget#mediaBin::item { border-radius:4px; padding:3px; }" +
            ('QListWidget#mediaBin::item:selected { background:' + PAINT["clip_video"] + ';') +
            (' color:' + PAINT["paper"] + '; }') +
            ('QPushButton#assemblePrimary { background:' + PAINT["accent"] + '; color:#fff;') +
            " border:none; border-radius:6px; padding:7px 14px;"
            " font-size:13px; font-weight:700; }" +
            ('QPushButton#assemblePrimary:hover { background:' + PAINT["accent_text"] + '; }') +
            ('QTabBar#workspaceTabs::tab { color:' + PAINT["muted"] + '; background:transparent;') +
            " padding:7px 13px; margin-right:2px; border-radius:6px; }" +
            ('QTabBar#workspaceTabs::tab:selected { color:' + PAINT["paper"] + ';') +
            (' background:' + PAINT["border"] + '; }') +
            ('QTabBar#workspaceTabs::tab:hover { color:' + PAINT["text"] + '; }') +
            ('QTabBar#sequenceTabs::tab { color:' + PAINT["muted"] + '; background:transparent;') +
            " padding:4px 9px; border-bottom:2px solid transparent; }"
            "QTabBar#sequenceTabs::tab:selected { color:#fff;" +
            (' border-bottom:2px solid ' + PAINT["cyan"] + '; }') +
            ('QTabBar#monitorTabs::tab { color:' + PAINT["muted"] + '; background:transparent;') +
            " padding:3px 5px; font-size:11px;"
            " border-bottom:2px solid transparent; }" +
            ('QTabBar#monitorTabs::tab:selected { color:' + PAINT["text"] + ';') +
            (' border-bottom:2px solid ' + PAINT["cyan"] + '; }'))
        if self.theme_name == "light":
            from ui.theme.editor_light import LIGHT_EDITOR_QSS
            self.setStyleSheet(self.styleSheet() + LIGHT_EDITOR_QSS)

        # ---------- top bar ----------
        header = QHBoxLayout()
        title = QLabel("ASSEMBLE")
        title.setObjectName("assembleTitle")
        title.setMinimumHeight(22)
        header.addWidget(title)
        self.lbl_project_name = QLabel("Untitled")
        self.lbl_project_name.setObjectName("projectBadge")
        self.lbl_project_name.setToolTip("Current project")
        header.addWidget(self.lbl_project_name)
        self.lbl_save_state = QLabel("Saved")
        self.lbl_save_state.setObjectName("saveBadge")
        self.lbl_save_state.setToolTip("Project save state")
        header.addWidget(self.lbl_save_state)
        self.lbl_pipeline = QLabel("")
        self.lbl_pipeline.setObjectName("assembleHint")
        self.lbl_pipeline.setToolTip("Pipeline completion")
        header.addWidget(self.lbl_pipeline)
        header.addSpacing(8)
        self.workspace_tabs = QTabBar()
        self.workspace_tabs.setAccessibleName("Workspace")
        self.workspace_tabs.setDrawBase(False)
        self.workspace_tabs.setExpanding(False)
        for name in ("Edit", "Color", "Audio", "Delivery"):
            self.workspace_tabs.addTab(name)
        self.workspace_tabs.setObjectName("workspaceTabs")
        self.workspace_tabs.setMinimumWidth(280)
        self.workspace_tabs.setToolTip(
            "Workspace layout: Edit, Color, Audio, Delivery")
        self.workspace_tabs.currentChanged.connect(self.apply_workspace)
        for index, key in enumerate(
                ("Ctrl+Alt+1", "Ctrl+Alt+2", "Ctrl+Alt+3", "Ctrl+Alt+4")):
            QShortcut(
                QKeySequence(key), self, context=Qt.WidgetWithChildrenShortcut,
                activated=lambda i=index: self.workspace_tabs.setCurrentIndex(i))
        header.addSpacing(12)
        header.addWidget(self.workspace_tabs)
        self.workspace_combo = QComboBox()
        for name in ("Edit", "Color", "Audio", "Delivery"):
            self.workspace_combo.addItem(name)
        self.workspace_combo.setToolTip("Workspace layout")
        self.workspace_combo.currentIndexChanged.connect(
            self.apply_workspace)
        self.workspace_combo.hide()
        header.addWidget(self.workspace_combo)
        self.lbl_format = QLabel("1080 x 1920 | 30 fps")
        self.lbl_format.setObjectName("formatBadge")
        self.lbl_format.setToolTip("Project resolution and frame rate")
        header.addSpacing(10)
        header.addWidget(self.lbl_format)
        header.addStretch()
        self.btn_focus = QPushButton("Focus")
        self.btn_focus.setCheckable(True)
        self.btn_focus.setToolTip("Focus the Program Monitor; hide side panels and timeline")
        self.btn_focus.toggled.connect(self.toggle_focus_monitor)
        header.addWidget(self.btn_focus)
        self.btn_inspector = QPushButton("Inspector")
        self.btn_inspector.setCheckable(True)
        self.btn_inspector.setChecked(True)
        self.btn_inspector.setToolTip("Show or hide the Inspector")
        self.btn_inspector.toggled.connect(self.toggle_inspector)
        header.addWidget(self.btn_inspector)
        help_btn = QPushButton("?")
        help_btn.setFixedWidth(32)
        help_btn.setIcon(icon("help", PAINT["text"], 15))
        help_btn.setToolTip("Assemble help and shortcuts (F1)")
        help_btn.clicked.connect(self.open_help)
        header.addWidget(help_btn)
        for label, slot, icon_name, tip in (
            ("Undo", self.undo, "undo", "Undo the last edit (Ctrl+Z)"),
            ("Redo", self.redo, "redo", "Redo the last edit (Ctrl+Shift+Z)"),
            ("Apply", self.apply_edits, "check",
             "Apply the Video track back to the project")):
            button = QPushButton(label)
            button.setIcon(icon(icon_name, PAINT["text"], 15))
            button.setToolTip(tip)
            button.clicked.connect(slot)
            if label == "Undo":
                self.btn_undo = button
            elif label == "Redo":
                self.btn_redo = button
            header.addWidget(button)
        self.btn_agent = QPushButton("Agent")
        self.btn_agent.setIcon(icon("sparkles", PAINT["text"], 15))
        self.btn_agent.setToolTip(
            "Recap Copilot: chat instructions and autopilot editing")
        self.btn_agent.clicked.connect(self.open_agent)
        header.addWidget(self.btn_agent)
        self.btn_export = QPushButton("Export")
        self.btn_export.setIcon(icon("external", PAINT["paper"], 15))
        self.btn_export.setToolTip("Choose resolution, frame rate and quality")
        self.btn_export.setObjectName("assemblePrimary")
        self.btn_export.setAccessibleName("Export video")
        self.btn_export.clicked.connect(self.export_video)
        header.addWidget(self.btn_export)
        self.btn_pause_export = QPushButton("Pause")
        self.btn_pause_export.clicked.connect(self.toggle_export_pause)
        self.btn_pause_export.hide()
        header.addWidget(self.btn_pause_export)
        self.btn_cancel_export = QPushButton("Cancel")
        self.btn_cancel_export.clicked.connect(self.cancel_export)
        self.btn_cancel_export.hide()
        header.addWidget(self.btn_cancel_export)
        self.header_widget = QWidget()
        self.header_widget.setLayout(header)
        layout.addWidget(self.header_widget)
        if self.embedded:
            self.header_widget.hide()

        # ---------- upper work area ----------
        upper = QSplitter(Qt.Horizontal)
        upper.setHandleWidth(6)
        upper.setChildrenCollapsible(False)

        left = QFrame()
        left.setObjectName("assemblePanel")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(12, 10, 12, 10)
        ll.setSpacing(7)
        media_title = QLabel("MEDIA LIBRARY")
        media_title.setObjectName("panelTitle")
        ll.addWidget(media_title)
        media_hint = QLabel("Drag items to the timeline")
        media_hint.setObjectName("assembleHint")
        media_hint.hide()
        self.lbl_media_count = QLabel("0 assets")
        self.lbl_media_count.setObjectName("assembleHint")
        ll.addWidget(self.lbl_media_count)
        self.lbl_media_empty = QLabel(
            "No media yet.\nUse Import to add video, audio, or images.")
        self.lbl_media_empty.setObjectName("assembleHint")
        self.lbl_media_empty.setWordWrap(True)
        ll.addWidget(self.lbl_media_empty)
        self.media_search = QLineEdit()
        self.media_search.setPlaceholderText("Search media...")
        self.media_search.setObjectName("mediaSearch")
        self.media_search.setAccessibleName("Media search")
        self.media_search.setClearButtonEnabled(True)
        ll.addWidget(self.media_search)
        self.bin_combo = QComboBox()
        self.bin_combo.setAccessibleName("Media bin filter")
        self.bin_combo.addItem("All Bins", "all")
        self.bin_combo.addItem("Unassigned", "unassigned")
        self.bin_combo.setToolTip("Filter media by user-created bin")
        self.bin_combo.currentIndexChanged.connect(
            lambda _index: self.media_bin.set_bin_filter(
                self.bin_combo.currentData()))
        bin_row = QHBoxLayout()
        bin_row.addWidget(self.bin_combo, 1)
        self.media_sort = QComboBox()
        self.media_sort.setAccessibleName("Media sort order")
        for label, key in (("Sort", "file"), ("Name", "name"),
                           ("Duration", "duration"),
                           ("Resolution", "resolution")):
            self.media_sort.addItem(label, key)
        self.media_sort.setToolTip("Sort media by metadata")
        self.media_sort.setMinimumWidth(104)
        self.media_sort.currentIndexChanged.connect(
            lambda _index: self.media_bin.sort_by(
                self.media_sort.currentData()))
        bin_row.addWidget(self.media_sort)
        ll.addLayout(bin_row)
        self.bin_list = BinDropList()
        self.bin_list.setAccessibleName("Media bins")
        self.bin_list.setMaximumHeight(74)
        if self.theme_name == "light":
            self.bin_list.setStyleSheet(
                ('QTreeWidget { background:' + PAINT["paper"] + '; color:' + PAINT["panel"] + ';') +
                (' border:1px solid ' + PAINT["text"] + '; border-radius:5px; }') +
                "QTreeWidget::item { padding:3px; }" +
                ('QTreeWidget::item:selected { background:' + PAINT["text"] + ';') +
                (' color:' + PAINT["panel"] + '; }'))
        self.bin_list.setToolTip("Drag media here to assign it to a bin")
        self.bin_list.mediaDropped.connect(self.assign_media_bin)
        self.bin_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bin_list.customContextMenuRequested.connect(self.bin_menu)
        ll.addWidget(self.bin_list)
        self.library_tabs = QTabBar()
        for label in ("All", "Video", "Audio", "Images"):
            self.library_tabs.addTab(label)
        self.library_tabs.setExpanding(False)
        self.library_tabs.setDrawBase(False)
        media_view_row = QHBoxLayout()
        media_view_row.addWidget(self.library_tabs)
        media_view_row.addStretch()
        self.btn_media_grid = QPushButton("Grid")
        self.btn_media_list = QPushButton("List")
        for button, mode in ((self.btn_media_grid, "grid"),
                             (self.btn_media_list, "list")):
            button.setCheckable(True)
            button.setAccessibleName(f"Media {mode} view")
            button.setToolTip(f"Show media as {mode}")
            button.clicked.connect(
                lambda _checked=False, m=mode:
                self._set_media_view_mode(m))
            media_view_row.addWidget(button)
        self.btn_media_grid.setChecked(True)
        ll.addLayout(media_view_row)
        self.media_bin = MediaBin()
        self.media_bin.setObjectName("mediaBin")
        self.media_bin.setAccessibleName("Media library")
        self.media_bin.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if self.theme_name == "light":
            self.media_bin.setStyleSheet(
                ('QListWidget#mediaBin { background:' + PAINT["paper"] + '; color:' + PAINT["panel"] + ';') +
                (' border:1px solid ' + PAINT["text"] + '; }') +
                "QListWidget#mediaBin::item:selected {" +
                (' background:' + PAINT["text"] + '; color:' + PAINT["panel"] + '; }'))
        self.media_bin.setContextMenuPolicy(Qt.CustomContextMenu)
        self.media_bin.customContextMenuRequested.connect(
            self.media_bin_menu)
        self.media_bin.itemDoubleClicked.connect(
            lambda item: self.open_source_monitor(item.data(Qt.UserRole)))
        self.media_bin.model().rowsInserted.connect(
            lambda *_: self._update_media_empty())
        self.media_search.textChanged.connect(self.media_bin.set_search)
        self.media_search.textChanged.connect(
            lambda *_: self._update_media_empty())
        filters = ("all", "video", "audio", "images")
        self.library_tabs.currentChanged.connect(
            lambda index: (self.media_bin.set_filter(filters[index]),
                           self._update_media_empty()))
        import_row = QHBoxLayout()
        import_btn = QPushButton("Import")
        import_btn.setIcon(icon("folder", PAINT["text"], 15))
        import_btn.setToolTip("Import video, audio or comic images")
        import_btn.clicked.connect(self.import_media)
        add_btn = QPushButton("Add")
        add_btn.setIcon(icon("plus", PAINT["text"], 15))
        add_btn.setToolTip("Add the selected media at the playhead")
        add_btn.clicked.connect(lambda: self.add_media_to_timeline(
            self.media_bin.currentItem().data(Qt.UserRole)
            if self.media_bin.currentItem() else ""))
        source_btn = QPushButton("Src")
        self.btn_source = source_btn
        source_btn.setToolTip("Open the selected media in the Source Monitor")
        source_btn.clicked.connect(lambda: self.open_source_monitor(
            self.media_bin.currentItem().data(Qt.UserRole)
            if self.media_bin.currentItem() else ""))
        import_row.addWidget(import_btn)
        import_row.addWidget(add_btn)
        import_row.addWidget(source_btn)
        ll.addLayout(import_row)
        ll.addWidget(self.media_bin, 1)
        self.media_details = QLabel("Select media to see details.")
        self.media_details.setObjectName("assembleHint")
        self.media_details.setWordWrap(True)
        self.media_details.setMinimumHeight(34)
        self.media_details.setMaximumHeight(58)
        self.media_details.setToolTip("Selected media metadata")
        self.media_bin.currentItemChanged.connect(
            lambda current, _previous: self.update_media_details(current))
        ll.addWidget(self.media_details)
        self.btn_tour = QPushButton("Take a quick tour")
        self.btn_tour.setToolTip("Four short steps for first-time editors")
        self.btn_tour.clicked.connect(self.open_tour)
        self.btn_tour.hide()
        library_row = QHBoxLayout()
        effects_btn = QToolButton()
        effects_btn.setText("Effects")
        effects_btn.setToolTip("Apply an effect preset to the selected clip")
        effects_btn.setPopupMode(QToolButton.MenuButtonPopup)
        effects_btn.clicked.connect(self.open_preset_library)
        effects_menu = QMenu(effects_btn)
        effects_menu.addAction("Browse visual library...",
                               self.open_preset_library)
        effects_menu.addSeparator()
        for name in self.EFFECT_PRESETS:
            effects_menu.addAction(
                name, lambda checked=False, n=name: self.apply_effect_preset(n))
        effects_btn.setMenu(effects_menu)
        transitions_btn = QToolButton()
        transitions_btn.setText("Transitions")
        transitions_btn.setToolTip("Add a transition from the previous clip")
        transitions_btn.setPopupMode(QToolButton.MenuButtonPopup)
        transitions_btn.clicked.connect(self.open_preset_library)
        transitions_menu = QMenu(transitions_btn)
        transitions_menu.addAction("Browse visual library...",
                                   self.open_preset_library)
        transitions_menu.addSeparator()
        for label, style in (
            ("Fade", "fade"), ("Wipe left", "wipeleft"),
            ("Wipe right", "wiperight"), ("Slide left", "slideleft"),
            ("Circle open", "circleopen"),
        ):
            transitions_menu.addAction(
                label, lambda checked=False, s=style:
                self.apply_transition_preset(s))
        transitions_btn.setMenu(transitions_menu)
        new_bin = QPushButton("New Bin")
        new_bin.setToolTip(
            "Create a media bin; use Parent/Child for nested bins")
        new_bin.clicked.connect(self.new_media_bin)
        library_row.addWidget(effects_btn)
        library_row.addWidget(transitions_btn)
        library_row.addWidget(new_bin)
        ll.addLayout(library_row)
        left_scroll = QScrollArea()
        left_scroll.setObjectName("mediaScroll")
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.horizontalScrollBar().setVisible(False)
        left_scroll.horizontalScrollBar().setFixedHeight(0)
        left_scroll.setWidget(left)
        from ui.components.asset_workspace import AssetWorkspace
        left_tabs = QTabWidget()
        left_tabs.setDocumentMode(True)
        left_tabs.setAccessibleName("Library workspaces")
        left_tabs.tabBar().setUsesScrollButtons(True)
        left_tabs.tabBar().setStyleSheet(
            "QTabBar::tab { padding:6px 6px; font-size:11px; }")
        left_tabs.addTab(left_scroll, "Media")
        # M1 library workspaces: shared rail/search/card grammar over
        # native presets (transitions/titles/captions/effects/audio).
        self.library_panels = {}
        for label, kind, hint in (
                ("Transitions", "transition",
                 "Drag onto a clip boundary, or Apply to the selected "
                 "or playhead boundary."),
                ("Titles", "title",
                 "Drag to the timeline, or Apply at the playhead."),
                ("Captions", "caption",
                 "Apply a caption style to the whole project. "
                 "Export-real via ASS."),
                ("Effects", "effect",
                 "Drag onto a clip, or Apply to the selected clip."),
                ("Audio", "audio",
                 "Bundled CC0 SFX and music. Drag or Apply at the "
                 "playhead; music ducks under narration.")):
            panel = self._build_library_panel(label, kind, hint)
            left_tabs.addTab(panel, label)
            self.library_panels[kind] = panel
        self.asset_panels = []
        self.asset_workspace = None
        for label, kind in (("Overlays", "overlay"),
                            ("LUTs", "lut")):
            panel = AssetWorkspace(parent=self)
            panel.set_kind(kind)
            panel.category_tabs.hide()
            panel.assetActivated.connect(self.apply_asset_from_workspace)
            left_tabs.addTab(panel, label)
            self.asset_panels.append(panel)
            if self.asset_workspace is None:
                self.asset_workspace = panel
        left_tabs.setMinimumWidth(340)
        upper.addWidget(left_tabs)
        left_scroll.setMinimumWidth(280)
        self.library_panel = left
        self.left_tabs = left_tabs

        center = QFrame()
        center.setObjectName("assemblePanel")
        cl = QVBoxLayout(center)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(7)
        monitor_row = QHBoxLayout()
        self.monitor_tabs = QTabBar()
        self.monitor_tabs.setObjectName("monitorTabs")
        self.monitor_tabs.setAccessibleName("Monitor mode")
        self.monitor_tabs.setDrawBase(False)
        self.monitor_tabs.setExpanding(False)
        self.monitor_tabs.setMinimumWidth(164)
        self.monitor_tabs.addTab("Program")
        self.monitor_tabs.addTab("Source")
        self.monitor_tabs.currentChanged.connect(self._monitor_mode_changed)
        monitor_row.addWidget(self.monitor_tabs)
        monitor_row.addStretch()
        self.btn_scopes = QPushButton("Scopes")
        self.btn_scopes.setCheckable(True)
        self.btn_scopes.setToolTip("Toggle live RGB histogram scopes")
        self.btn_scopes.toggled.connect(self.toggle_scopes)
        monitor_row.addWidget(self.btn_scopes)
        self.btn_safe = QPushButton("Safe")
        self.btn_safe.setCheckable(True)
        self.btn_safe.setToolTip("Toggle title-safe and action-safe guides")
        self.btn_safe.toggled.connect(self.toggle_safe_areas)
        monitor_row.addWidget(self.btn_safe)
        self.btn_composite = QPushButton("Preview")
        self.btn_composite.setToolTip(
            "Render a low-resolution preview with overlays, captions "
            "and transitions")
        self.btn_composite.clicked.connect(self.build_composite_preview)
        monitor_row.addWidget(self.btn_composite)
        self.preview_quality = QComboBox()
        for label, value in (("Full", 1.0), ("1/2", 0.5), ("1/4", 0.25)):
            self.preview_quality.addItem(label, value)
        self.preview_quality.setToolTip("Preview playback resolution")
        current_scale = float(
            self.project.settings.get("preview_scale", 1.0) or 1.0)
        qindex = self.preview_quality.findData(current_scale)
        self.preview_quality.setCurrentIndex(max(0, qindex))
        self.preview_quality.currentIndexChanged.connect(
            self.set_preview_scale)
        monitor_row.addWidget(self.preview_quality)
        self.lbl_aspect = QLabel("9:16")
        self.lbl_aspect.setObjectName("formatBadge")
        monitor_row.addWidget(self.lbl_aspect)
        self.lbl_nested = QLabel("NESTED")
        self.lbl_nested.setObjectName("nestedBadge")
        self.lbl_nested.setToolTip("This clip references another sequence")
        self.lbl_nested.hide()
        monitor_row.addWidget(self.lbl_nested)
        self.lbl_monitor = QLabel("Fit")
        self.lbl_monitor.setObjectName("assembleHint")
        monitor_row.addWidget(self.lbl_monitor)
        cl.addLayout(monitor_row)
        self.preview = ProgramMonitor("Timeline Preview")
        self.preview.setAccessibleName("Program monitor")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(220)
        _preview_bg = PAINT["ink"] if self.theme_name == "dark" else PAINT["paper"]
        _preview_fg = "#888" if self.theme_name == "dark" else PAINT["faint"]
        self.preview.setStyleSheet(
            f"background:{_preview_bg}; color:{_preview_fg};" +
            (' border:1px solid ' + PAINT["border"] + '; border-radius:4px;'))
        self.preview.set_surface(_preview_bg)
        self.preview.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.preview.setAttribute(Qt.WA_NoSystemBackground, False)
        self.preview.setAutoFillBackground(True)
        self.native_preview = NativePreviewSurface(self.preview)
        self.native_preview.hide()
        self._compare_before = False
        self.compare_badge = QLabel("BEFORE", self.preview)
        self.compare_badge.setGeometry(10, 10, 72, 22)
        self.compare_badge.setAlignment(Qt.AlignCenter)
        self.compare_badge.setObjectName("compareBadge")
        self.compare_badge.hide()
        self.preview.installEventFilter(self)
        self.mpv_preview = MpvPreview(self.preview)
        self.mpv_preview.setGeometry(self.preview.rect())
        self.mpv_preview.hide()
        self._mpv_mode = False
        self._source_mode = False
        self._source_path = ""
        self._source_duration = 0.0
        self._source_time = 0.0
        self._source_timer = QTimer(self)
        self._source_timer.setInterval(200)
        self._source_timer.timeout.connect(self._source_tick)

        self.safe_overlay = SafeAreaOverlay(self.preview)
        self.safe_overlay.setGeometry(self.preview.rect())
        self.safe_overlay.hide()
        self.scope_overlay = ScopesOverlay(self.preview)
        self.scope_overlay.setGeometry(
            max(0, self.preview.width() - 200),
            max(0, self.preview.height() - 120), 190, 110)
        self.scope_overlay.hide()
        self._scope_timer = QTimer(self)
        self._scope_timer.setInterval(250)
        self._scope_timer.timeout.connect(self.update_scopes)
        cl.addWidget(self.preview, 1)
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.setAccessibleName("Timeline scrub")
        self.scrub.setRange(0, 1000)
        self.scrub.setToolTip("Scrub the sequence")
        if self.theme_name == "light":
            self.scrub.setStyleSheet(
                "QSlider::groove:horizontal { height:4px;" +
                (' background:' + PAINT["text"] + '; border-radius:2px; }') +
                "QSlider::handle:horizontal { width:12px; margin:-4px 0;" +
                (' background:' + PAINT["accent"] + '; border-radius:6px; }'))
        self.scrub.sliderMoved.connect(self.scrub_to)
        cl.addWidget(self.scrub)
        transport = QHBoxLayout()
        go_start = QPushButton("|<")
        go_start.setFixedWidth(34)
        go_start.setToolTip("Go to sequence start (Home)")
        go_start.clicked.connect(self.go_start)
        transport.addWidget(go_start)
        prev_frame = QPushButton("<")
        prev_frame.setFixedWidth(30)
        prev_frame.setToolTip("Previous frame (,)")
        prev_frame.clicked.connect(lambda: self.step_frame(-1))
        transport.addWidget(prev_frame)
        self.btn_play = QPushButton("Play")
        self.btn_play.setMinimumWidth(68)
        self.btn_play.setAccessibleName("Play or pause")
        self.btn_play.setIcon(icon("play", PAINT["text"], 15))
        self.btn_play.setToolTip("Play or pause the sequence (Space)")
        self.btn_play.clicked.connect(self.toggle_playback)
        transport.addWidget(self.btn_play)
        next_frame = QPushButton(">")
        next_frame.setFixedWidth(30)
        next_frame.setToolTip("Next frame (.)")
        next_frame.clicked.connect(lambda: self.step_frame(1))
        transport.addWidget(next_frame)
        go_end = QPushButton(">|")
        go_end.setFixedWidth(34)
        go_end.setToolTip("Go to sequence end (End)")
        go_end.clicked.connect(self.go_end)
        transport.addWidget(go_end)
        stop = QPushButton("Stop")
        self.btn_stop = stop
        stop.setToolTip("Stop playback without moving the playhead")
        stop.clicked.connect(self.transport_stop)
        transport.addWidget(stop)
        self.btn_loop = QPushButton("Loop")
        self.btn_loop.setCheckable(True)
        self.btn_loop.setToolTip("Loop playback")
        self.btn_loop.toggled.connect(self.set_loop_enabled)
        transport.addWidget(self.btn_loop)
        self.btn_audition = QPushButton("Audition")
        self.btn_audition.setToolTip("Audition the selected clip's narration")
        self.btn_audition.clicked.connect(self.toggle_audition)
        transport.addWidget(self.btn_audition)
        fullscreen = QPushButton("Full")
        self.btn_fullscreen = fullscreen
        fullscreen.setToolTip("Fullscreen program monitor (Esc to close)")
        fullscreen.clicked.connect(self.toggle_fullscreen_preview)
        transport.addWidget(fullscreen)
        transport.addStretch()
        self.master_meter = AudioMeter()
        transport.addWidget(self.master_meter)
        self.lbl_time = QLabel("00:00:00:00")
        self.lbl_time.setObjectName("timecode")
        transport.addWidget(self.lbl_time)
        cl.addLayout(transport)
        upper.addWidget(center)
        center.setMinimumWidth(380)
        self.monitor_panel = center

        right = QFrame()
        right.setObjectName("assemblePanel")
        self.inspector_panel = right
        right_outer = QVBoxLayout(right)
        right_outer.setContentsMargins(0, 0, 0, 0)
        inspector_body = QWidget()
        inspector_body.setObjectName("transparentPage")
        rl = QVBoxLayout(inspector_body)
        rl.setContentsMargins(12, 10, 12, 10)
        rl.setSpacing(8)
        inspector_title = QLabel("INSPECTOR")
        inspector_title.setObjectName("panelTitle")
        rl.addWidget(inspector_title)
        self.lbl_inspector_name = QLabel("Nothing selected")
        self.lbl_inspector_name.setObjectName("inspectorName")
        rl.addWidget(self.lbl_inspector_name)
        self.lbl_inspector_details = QLabel(
            "Select a clip to edit effects, transitions and keyframes.")
        self.lbl_inspector_details.setObjectName("assembleHint")
        self.lbl_inspector_details.setWordWrap(True)
        self.lbl_inspector_details.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_inspector_details.setMaximumWidth(292)
        rl.addWidget(self.lbl_inspector_details)

        # M2: Video / Color / Speed / Audio first; legacy Clip /
        # Effects / Motion / Mixer / AI pages follow in the same tab
        # widget so no existing control is lost.
        self.inspector_tabs = InspectorTabs()
        self.inspector_tabs.on_edit = self.on_inspector_edit
        self.inspector_tabs.compare_changed.connect(
            self.on_compare_changed)
        self.inspector_tabs.setObjectName("inspectorTabs")
        self.inspector_tabs.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.inspector_tabs.setMinimumWidth(0)
        self.inspector_tabs.setAccessibleName("Inspector tabs")
        self.inspector_tabs.setStyleSheet(
            "QTabWidget::pane { border:none; background:transparent; }" +
            ('QTabBar::tab { background:transparent; color:' + PAINT["muted"] + ';') +
            " padding:5px 8px; font-size:11px;"
            " border-bottom:2px solid transparent; }" +
            ('QTabBar::tab:selected { color:' + PAINT["text"] + ';') +
            (' border-bottom:2px solid ' + PAINT["accent"] + '; }') +
            ('QTabBar::tab:hover { color:' + PAINT["text"] + '; }'))
        edit_page = QWidget()
        edit_page.setObjectName("transparentPage")
        edit_layout = QVBoxLayout(edit_page)
        edit_layout.setContentsMargins(0, 8, 0, 0)
        edit_layout.setSpacing(6)
        motion_page = QWidget()
        motion_page.setObjectName("transparentPage")
        motion_layout = QVBoxLayout(motion_page)
        motion_layout.setContentsMargins(0, 8, 0, 0)
        motion_layout.setSpacing(6)
        effects_page = QWidget()
        effects_page.setObjectName("transparentPage")
        effects_layout = QVBoxLayout(effects_page)
        effects_layout.setContentsMargins(0, 8, 0, 0)
        effects_layout.setSpacing(6)
        info_page = QWidget()
        info_page.setObjectName("transparentPage")
        info_layout = QVBoxLayout(info_page)
        info_layout.setContentsMargins(0, 8, 0, 0)
        info_layout.setSpacing(6)
        mixer_page = QWidget()
        mixer_page.setObjectName("transparentPage")
        mixer_layout = QVBoxLayout(mixer_page)
        mixer_layout.setContentsMargins(0, 8, 0, 0)
        mixer_layout.setSpacing(6)
        mixer_title = QLabel("AUDIO MIXER")
        mixer_title.setObjectName("panelTitle")
        mixer_layout.addWidget(mixer_title)
        self.mixer_rows = {}
        for key, label in (("bus_dialogue", "Dialogue"),
                           ("bus_music", "Music"),
                           ("bus_effects", "Effects")):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setFixedWidth(58)
            name.setObjectName("mutedLabel11")
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 200)
            slider.setValue(int(float(
                self.project.settings.get(key, 1.0)) * 100))
            slider.setToolTip(f"{label} bus gain")
            meter = QProgressBar()
            meter.setRange(0, 100)
            meter.setValue(0)
            meter.setTextVisible(False)
            meter.setFixedWidth(52)
            meter.setObjectName("mixerMeter")
            slider.valueChanged.connect(
                lambda value, key=key: self.apply_bus_gain(key, value))
            mute = QPushButton("M")
            mute.setCheckable(True)
            mute.setFixedWidth(26)
            mute.setToolTip(f"Mute {label} bus")
            mute.setChecked(bool(self.project.settings.get(
                "bus_mute_" + key.replace("bus_", ""), False)))
            mute.toggled.connect(
                lambda checked, key=key: self.apply_bus_mute(key, checked))
            solo = QPushButton("S")
            solo.setCheckable(True)
            solo.setFixedWidth(26)
            solo.setToolTip(f"Solo {label} bus")
            solo.setChecked(bool(self.project.settings.get(
                "bus_solo_" + key.replace("bus_", ""), False)))
            solo.toggled.connect(
                lambda checked, key=key: self.apply_bus_solo(key, checked))
            row.addWidget(name)
            row.addWidget(slider, 1)
            row.addWidget(meter)
            row.addWidget(mute)
            row.addWidget(solo)
            mixer_layout.addLayout(row)
            self.mixer_rows[key] = (slider, meter, mute, solo)
        mixer_layout.addStretch()
        captions_page = QWidget()
        captions_page.setObjectName("transparentPage")
        captions_layout = QVBoxLayout(captions_page)
        captions_layout.setContentsMargins(0, 8, 0, 0)
        captions_layout.setSpacing(6)
        captions_title = QLabel("CAPTION LIST")
        captions_title.setObjectName("panelTitle")
        captions_layout.addWidget(captions_title)
        self.caption_list = QListWidget()
        self.caption_list.setAlternatingRowColors(True)
        self.caption_list.setObjectName("captionList")
        self.caption_list.itemDoubleClicked.connect(
            lambda item: self.edit_caption_from_list(item))
        self.caption_list.itemClicked.connect(
            lambda item: self.seek_caption(item))
        captions_layout.addWidget(self.caption_list, 1)
        caption_buttons = QHBoxLayout()
        add_caption = QPushButton("Add")
        add_caption.clicked.connect(self.add_caption)
        edit_caption = QPushButton("Edit")
        edit_caption.clicked.connect(self.edit_selected_caption)
        remove_caption = QPushButton("Delete")
        remove_caption.clicked.connect(self.delete_selected_caption)
        caption_buttons.addWidget(add_caption)
        caption_buttons.addWidget(edit_caption)
        caption_buttons.addWidget(remove_caption)
        captions_layout.addLayout(caption_buttons)
        ai_page = QWidget()
        ai_page.setObjectName("transparentPage")
        ai_layout = QVBoxLayout(ai_page)
        ai_layout.setContentsMargins(0, 8, 0, 0)
        ai_layout.setSpacing(8)
        ai_title = QLabel("AI ACTIONS")
        ai_title.setObjectName("panelTitle")
        ai_layout.addWidget(ai_title)
        semantic_title = QLabel("SEMANTIC SEARCH")
        semantic_title.setObjectName("panelTitle")
        ai_layout.addWidget(semantic_title)
        self.semantic_input = QLineEdit()
        self.semantic_input.setPlaceholderText("Character or entity name")
        self.semantic_input.returnPressed.connect(self._find_semantic_shots)
        ai_layout.addWidget(self.semantic_input)
        find_btn = QPushButton("Find shots")
        find_btn.clicked.connect(self._find_semantic_shots)
        ai_layout.addWidget(find_btn)
        self.semantic_results = QListWidget()
        self.semantic_results.setMaximumHeight(130)
        self.semantic_results.itemClicked.connect(
            self._open_semantic_shot)
        ai_layout.addWidget(self.semantic_results)
        beats_title = QLabel("BEATS")
        beats_title.setObjectName("panelTitle")
        ai_layout.addWidget(beats_title)
        self.semantic_beats = QListWidget()
        self.semantic_beats.setMaximumHeight(110)
        self.semantic_beats.itemClicked.connect(self._select_beat)
        ai_layout.addWidget(self.semantic_beats)
        self.semantic_narration = QLineEdit()
        self.semantic_narration.setPlaceholderText("New narration for beat")
        ai_layout.addWidget(self.semantic_narration)
        preview_beat = QPushButton("Preview beat change")
        preview_beat.clicked.connect(self._preview_beat_change)
        ai_layout.addWidget(preview_beat)
        apply_beat = QPushButton("Apply to beat")
        apply_beat.clicked.connect(self._apply_beat_change)
        ai_layout.addWidget(apply_beat)
        self.btn_regenerate_voice = QPushButton("Regenerate voice")
        self.btn_regenerate_voice.clicked.connect(self._regenerate_beat_voice)
        ai_layout.addWidget(self.btn_regenerate_voice)
        self.btn_regen_outdated = QPushButton("Regenerate outdated voice")
        self.btn_regen_outdated.clicked.connect(
            self._regenerate_outdated_voice)
        ai_layout.addWidget(self.btn_regen_outdated)
        wasm_title = QLabel("WASM EFFECT")
        wasm_title.setObjectName("panelTitle")
        ai_layout.addWidget(wasm_title)
        self.wasm_effect_combo = QComboBox()
        self.wasm_effect_combo.addItem("No WASM plugin loaded", "")
        ai_layout.addWidget(self.wasm_effect_combo)
        self.wasm_param_box = QWidget()
        self.wasm_param_form = QFormLayout(self.wasm_param_box)
        self.wasm_param_form.setContentsMargins(0, 0, 0, 0)
        self.wasm_param_form.setSpacing(4)
        self._wasm_param_widgets = {}
        ai_layout.addWidget(self.wasm_param_box)
        self.wasm_effect_combo.currentIndexChanged.connect(
            self._rebuild_wasm_params)
        preset_row = QHBoxLayout()
        self.wasm_preset_combo = QComboBox()
        self.wasm_preset_combo.addItem("No preset", "")
        self.wasm_preset_combo.currentIndexChanged.connect(
            self._apply_wasm_preset)
        preset_row.addWidget(self.wasm_preset_combo, 1)
        save_preset = QPushButton("Save preset")
        save_preset.clicked.connect(self._save_wasm_preset)
        preset_row.addWidget(save_preset)
        rename_preset = QPushButton("Rename")
        rename_preset.clicked.connect(self._rename_wasm_preset)
        preset_row.addWidget(rename_preset)
        delete_preset = QPushButton("Delete")
        delete_preset.clicked.connect(self._delete_wasm_preset)
        preset_row.addWidget(delete_preset)
        ai_layout.addLayout(preset_row)
        wasm_apply = QPushButton("Apply WASM effect to selected clip")
        wasm_apply.clicked.connect(self._apply_wasm_effect)
        ai_layout.addWidget(wasm_apply)
        self.btn_short_beat = QPushButton("Create Short from beat")
        self.btn_short_beat.clicked.connect(self._short_from_beat)
        ai_layout.addWidget(self.btn_short_beat)
        self.semantic_preview = QTextEdit()
        self.semantic_preview.setReadOnly(True)
        self.semantic_preview.setMaximumHeight(90)
        self.semantic_preview.setPlaceholderText(
            "Before/after preview appears here")
        ai_layout.addWidget(self.semantic_preview)
        self.plan_input = QLineEdit()
        self.plan_input.setPlaceholderText(
            "Plan: replace narration in beat_2 with \"new line\"")
        ai_layout.addWidget(self.plan_input)
        build_plan_btn = QPushButton("Build plan")
        build_plan_btn.clicked.connect(self._build_agent_plan)
        ai_layout.addWidget(build_plan_btn)
        self.plan_list = QListWidget()
        self.plan_list.setMaximumHeight(110)
        ai_layout.addWidget(self.plan_list)
        apply_plan_btn = QPushButton("Apply checked steps")
        apply_plan_btn.clicked.connect(self._apply_agent_plan)
        ai_layout.addWidget(apply_plan_btn)
        history_btn = QPushButton("Plan history")
        history_btn.clicked.connect(self.open_plan_history)
        ai_layout.addWidget(history_btn)
        auto_edit_ai = QPushButton("Auto Edit sequence")
        auto_edit_ai.clicked.connect(self.run_auto_edit)
        ai_layout.addWidget(auto_edit_ai)
        preview_ai = QPushButton("Build composite preview")
        preview_ai.clicked.connect(self.build_composite_preview)
        ai_layout.addWidget(preview_ai)
        agent_ai = QPushButton("Open Agent")
        agent_ai.clicked.connect(self.open_agent)
        ai_layout.addWidget(agent_ai)
        ai_hint = QLabel(
            "AI operations are reversible. Review the result before export.")
        ai_hint.setWordWrap(True)
        ai_hint.setObjectName("mutedLabel11")
        ai_layout.addWidget(ai_hint)
        ai_layout.addStretch()
        self._captions_page = captions_page
        self._info_page = info_page
        self.inspector_tabs.addTab(edit_page, "Clip")
        self.inspector_tabs.addTab(effects_page, "Effects")
        self.motion_tab_index = self.inspector_tabs.addTab(motion_page, "Motion")
        self.inspector_tabs.addTab(mixer_page, "Mixer")
        self.inspector_tabs.addTab(ai_page, "AI")
        edit_page.setMinimumHeight(280)
        motion_page.setMinimumHeight(280)
        self.inspector_tabs.setMinimumHeight(300)

        self.transform_container = QWidget()
        self.transform_container.setMinimumHeight(290)
        transform_layout = QVBoxLayout(self.transform_container)
        transform_layout.setContentsMargins(0, 0, 0, 0)
        transform_layout.setSpacing(4)
        transform_title = QLabel("TRANSFORM")
        transform_title.setObjectName("panelTitle")
        transform_layout.addWidget(transform_title)
        self.transform_fields = {}
        for name, minimum, maximum, step, default in (
            ("Scale", 0.5, 2.5, 0.05, 1.0),
            ("Position X", -2000, 2000, 10, 0),
            ("Position Y", -2000, 2000, 10, 0),
            ("Rotation", -180, 180, 1, 0),
            ("Opacity", 0.0, 1.0, 0.05, 1.0),
        ):
            row = QHBoxLayout()
            label = QLabel(name)
            label.setFixedWidth(68)
            label.setObjectName("mutedLabel11")
            spin = QDoubleSpinBox()
            spin.setRange(minimum, maximum)
            spin.setSingleStep(step)
            spin.setDecimals(2 if step < 1 else 0)
            spin.setValue(default)
            spin.setKeyboardTracking(False)
            spin.editingFinished.connect(self.apply_transform)
            self.transform_fields[name] = spin
            row.addWidget(label)
            row.addWidget(spin, 1)
            transform_layout.addLayout(row)
        reset_transform = QPushButton("Reset Transform")
        reset_transform.clicked.connect(self.reset_transform)
        transform_layout.addWidget(reset_transform)
        motion_layout.addWidget(self.transform_container)

        self.speed_container = QWidget()
        self.speed_container.setMinimumHeight(90)
        speed_layout = QVBoxLayout(self.speed_container)
        speed_layout.setContentsMargins(0, 0, 0, 0)
        speed_layout.setSpacing(4)
        speed_title = QLabel("TIMING")
        speed_title.setObjectName("panelTitle")
        speed_layout.addWidget(speed_title)
        speed_row = QHBoxLayout()
        speed_label = QLabel("Speed")
        speed_label.setFixedWidth(68)
        speed_label.setObjectName("mutedLabel11")
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.25, 4.0)
        self.speed_spin.setSingleStep(0.25)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setSuffix("--")
        self.speed_spin.setKeyboardTracking(False)
        self.speed_spin.editingFinished.connect(self.apply_speed)
        speed_row.addWidget(speed_label)
        speed_row.addWidget(self.speed_spin, 1)
        speed_layout.addLayout(speed_row)
        blend_row = QHBoxLayout()
        blend_label = QLabel("Blend")
        blend_label.setFixedWidth(68)
        blend_label.setObjectName("mutedLabel11")
        self.blend_combo = QComboBox()
        self.blend_combo.addItems([
            "normal", "screen", "multiply", "add", "overlay",
            "softlight", "difference", "darken", "lighten",
        ])
        self.blend_combo.currentTextChanged.connect(self.apply_blend)
        blend_row.addWidget(blend_label)
        blend_row.addWidget(self.blend_combo, 1)
        speed_layout.addLayout(blend_row)
        motion_layout.addWidget(self.speed_container)
        self.btn_freeze = QPushButton("Freeze Frame at Playhead")
        self.btn_freeze.setToolTip(
            "Capture the current frame and place it as a 2-second overlay")
        self.btn_freeze.clicked.connect(self.freeze_frame)
        motion_layout.addWidget(self.btn_freeze)
        self.btn_track = QPushButton("Track Point...")
        self.btn_track.setToolTip(
            "Click a point in the Program Monitor to generate motion keyframes")
        self.btn_track.clicked.connect(self.begin_tracking)
        motion_layout.addWidget(self.btn_track)
        self._track_clip = None

        self.angle_row = QWidget()
        angle_layout = QHBoxLayout(self.angle_row)
        angle_layout.setContentsMargins(0, 0, 0, 0)
        angle_label = QLabel("Angle cut")
        angle_label.setFixedWidth(68)
        angle_label.setObjectName("mutedLabel11")
        self.angle_combo = QComboBox()
        self.angle_combo.setToolTip(
            "Choose an angle to cut at the playhead; earlier footage keeps "
            "the previous angle")
        self.angle_combo.currentIndexChanged.connect(self.apply_angle)
        self.btn_add_angles = QPushButton("Add...")
        self.btn_add_angles.setToolTip("Attach additional camera angles")
        self.btn_add_angles.clicked.connect(self.add_angles)
        angle_layout.addWidget(angle_label)
        angle_layout.addWidget(self.angle_combo, 1)
        angle_layout.addWidget(self.btn_add_angles)
        self.btn_sync_angles = QPushButton("Sync")
        self.btn_sync_angles.setToolTip(
            "Align camera angles by waveform cross-correlation")
        self.btn_sync_angles.clicked.connect(self.sync_angles)
        angle_layout.addWidget(self.btn_sync_angles)
        self.btn_multicam = QPushButton("Viewer")
        self.btn_multicam.setToolTip(
            "Open the multicam angle grid and cut at the playhead")
        self.btn_multicam.clicked.connect(self.open_multicam_viewer)
        angle_layout.addWidget(self.btn_multicam)
        motion_layout.addWidget(self.angle_row)
        self.angle_row.hide()
        motion_layout.addStretch()

        self.adjust_container = QWidget()
        self.adjust_container.setMinimumHeight(230)
        adjust_layout = QVBoxLayout(self.adjust_container)
        adjust_layout.setContentsMargins(0, 0, 0, 0)
        adjust_layout.setSpacing(4)
        adjust_title = QLabel("QUICK COLOR")
        adjust_title.setObjectName("panelTitle")
        adjust_layout.addWidget(adjust_title)
        self.adjust_sliders = {}
        for name, minimum, maximum, initial in (
            ("brightness", -100, 100, 0),
            ("contrast", 0, 200, 100),
            ("saturation", 0, 200, 100),
            ("temperature", -100, 100, 0),
            ("gamma", 50, 200, 100),
        ):
            row = QHBoxLayout()
            label = QLabel(name.title())
            label.setFixedWidth(68)
            label.setObjectName("mutedLabel11")
            slider = QSlider(Qt.Horizontal)
            slider.setRange(minimum, maximum)
            slider.setValue(initial)
            slider.setEnabled(False)
            value = QLabel(f"{initial}")
            value.setFixedWidth(30)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setObjectName("mutedLabel11")
            slider.valueChanged.connect(
                lambda v, lbl=value: lbl.setText(str(v)))
            slider.sliderReleased.connect(
                lambda n=name: self.apply_inspector_adjust(n))
            self.adjust_sliders[name] = (slider, value)
            row.addWidget(label)
            row.addWidget(slider, 1)
            row.addWidget(value)
            adjust_layout.addLayout(row)
        edit_layout.addWidget(self.adjust_container)
        self.btn_color_balance = QPushButton("Color Balance...")
        self.btn_color_balance.setToolTip(
            "Balance shadows, midtones and highlights")
        self.btn_color_balance.clicked.connect(self.edit_color_balance)
        edit_layout.addWidget(self.btn_color_balance)
        self.btn_color_wheels = QPushButton("Color Wheels...")
        self.btn_color_wheels.setToolTip(
            "Visual shadows, midtones and highlights color wheels")
        self.btn_color_wheels.clicked.connect(self.edit_color_wheels)
        edit_layout.addWidget(self.btn_color_wheels)
        self.btn_lut = QPushButton("Load LUT...")
        self.btn_lut.setToolTip("Apply a .cube or .3dl 3D LUT")
        self.btn_lut.clicked.connect(self.edit_lut)
        edit_layout.addWidget(self.btn_lut)
        self.btn_lut_clear = QPushButton("Clear LUT")
        self.btn_lut_clear.clicked.connect(self.clear_lut)
        edit_layout.addWidget(self.btn_lut_clear)
        self.btn_curves = QPushButton("Keyframe Curves...")
        self.btn_curves.setToolTip(
            "Graph editor for volume, opacity, scale and speed")
        self.btn_curves.clicked.connect(self.edit_curve)
        edit_layout.addWidget(self.btn_curves)
        self.btn_open_nested = QPushButton("Open Nested Sequence")
        self.btn_open_nested.setToolTip(
            "Switch to the child sequence referenced by this clip")
        self.btn_open_nested.clicked.connect(self.open_nested_sequence)
        self.btn_open_nested.hide()
        edit_layout.addWidget(self.btn_open_nested)

        self.audio_volume_row = QWidget()
        audio_row = QHBoxLayout(self.audio_volume_row)
        audio_row.setContentsMargins(0, 0, 0, 0)
        audio_label = QLabel("Volume")
        audio_label.setFixedWidth(68)
        audio_label.setObjectName("mutedLabel11")
        self.audio_volume = QSlider(Qt.Horizontal)
        self.audio_volume.setRange(0, 200)
        self.audio_volume.setValue(100)
        self.audio_volume_value = QLabel("100")
        self.audio_volume_value.setFixedWidth(30)
        self.audio_volume_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.audio_volume.valueChanged.connect(
            lambda v: self.audio_volume_value.setText(str(v)))
        self.audio_volume.sliderReleased.connect(self.apply_audio_volume)
        audio_row.addWidget(audio_label)
        audio_row.addWidget(self.audio_volume, 1)
        audio_row.addWidget(self.audio_volume_value)
        edit_layout.addWidget(self.audio_volume_row)
        self.audio_volume_row.hide()

        self.audio_bus_row = QWidget()
        bus_layout = QHBoxLayout(self.audio_bus_row)
        bus_layout.setContentsMargins(0, 0, 0, 0)
        bus_label = QLabel("Bus")
        bus_label.setFixedWidth(68)
        bus_label.setObjectName("mutedLabel11")
        self.audio_bus = QComboBox()
        for name, label in (("dialogue", "Dialogue"),
                            ("music", "Music"),
                            ("effects", "Effects")):
            self.audio_bus.addItem(label, name)
        self.audio_bus.currentIndexChanged.connect(self.apply_audio_bus)
        bus_layout.addWidget(bus_label)
        bus_layout.addWidget(self.audio_bus, 1)
        edit_layout.addWidget(self.audio_bus_row)
        self.audio_bus_row.hide()

        self.duck_row = QWidget()
        duck_layout = QHBoxLayout(self.duck_row)
        duck_layout.setContentsMargins(0, 0, 0, 0)
        self.duck_check = QCheckBox("Duck under other audio")
        self.duck_check.toggled.connect(self.apply_ducking)
        self.duck_depth = QDoubleSpinBox()
        self.duck_depth.setRange(0.05, 1.0)
        self.duck_depth.setSingleStep(0.05)
        self.duck_depth.setDecimals(2)
        self.duck_depth.setSuffix("x")
        self.duck_depth.setKeyboardTracking(False)
        self.duck_depth.editingFinished.connect(self.apply_ducking)
        duck_layout.addWidget(self.duck_check, 1)
        duck_layout.addWidget(self.duck_depth)
        edit_layout.addWidget(self.duck_row)
        self.duck_row.hide()

        self.caption_row = QWidget()
        caption_layout = QVBoxLayout(self.caption_row)
        caption_layout.setContentsMargins(0, 0, 0, 0)
        caption_layout.setSpacing(5)
        caption_header = QLabel("CAPTION TEXT")
        caption_header.setObjectName("panelTitle")
        caption_layout.addWidget(caption_header)
        self.caption_text = QLineEdit()
        self.caption_text.setPlaceholderText("Caption text")
        caption_layout.addWidget(self.caption_text)
        apply_caption = QPushButton("Apply Caption Text")
        apply_caption.clicked.connect(self.apply_caption_text)
        caption_layout.addWidget(apply_caption)
        edit_layout.addWidget(self.caption_row)
        edit_layout.addStretch()
        self.caption_row.hide()

        for label, slot, icon_name, tip in (
            ("Edit Effects", self.edit_effects, "sparkles",
             "Brightness, contrast, saturation and fades"),
            ("Add Transition", self.set_clip_transition, "activity",
             "Choose a transition from the previous clip"),
        ):
            button = QPushButton(label)
            button.setIcon(icon(icon_name, PAINT["text"], 15))
            button.setToolTip(tip)
            button.clicked.connect(slot)
            if label == "Edit Effects":
                self.btn_inspector_effects = button
            elif label == "Add Transition":
                self.btn_inspector_transition = button
            effects_layout.addWidget(button)
        keys = QToolButton()
        keys.setText("Keyframes")
        keys.setToolTip("Edit volume, opacity, position and scale keyframes")
        keys.setPopupMode(QToolButton.InstantPopup)
        keys_menu = QMenu(keys)
        keys_menu.addAction("Volume Keys", self.edit_volume_keys)
        keys_menu.addAction("Opacity Keys", self.edit_opacity_keys)
        keys_menu.addAction("Position Keys", self.edit_position_keys)
        keys_menu.addAction("Scale Keys", self.edit_scale_keys)
        keys_menu.addSeparator()
        keys_menu.addAction("Curve Editor...", self.edit_curve)
        keys.setMenu(keys_menu)
        effects_layout.addWidget(keys)
        caption_btn = QPushButton("Caption Style")
        caption_btn.clicked.connect(self.caption_style)
        effects_layout.addWidget(caption_btn)
        effects_layout.addStretch()
        self.lbl_inspector_help = QLabel(
            "Track headers: V visible -- M mute -- L lock\n"
            "Tip: drag clip edges to trim. Shift+Delete ripple deletes.")
        self.lbl_inspector_help.setObjectName("assembleHint")
        self.lbl_inspector_help.setWordWrap(True)
        info_layout.addWidget(self.lbl_inspector_help)
        info_layout.addStretch()
        rl.addWidget(self.inspector_tabs, 1)
        inspector_scroll = QScrollArea()
        inspector_scroll.setWidgetResizable(True)
        inspector_scroll.setFrameShape(QFrame.NoFrame)
        inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inspector_scroll.setStyleSheet(
            "QScrollArea { background:transparent; border:none; }"
            "QScrollArea#mediaScroll QScrollBar:horizontal { height:0; max-height:0; }" +
            ('QScrollBar:vertical { background:' + PAINT["inset"] + '; width:7px; }') +
            ('QScrollBar::handle:vertical { background:' + PAINT["border_strong"] + ';') +
            " border-radius:3px; min-height:24px; }")
        inspector_scroll.setWidget(inspector_body)
        right_outer.addWidget(inspector_scroll)
        upper.addWidget(right)
        right.setMinimumWidth(300)
        right.setMaximumWidth(380)
        self.inspector_panel = right
        self.upper_splitter = upper
        upper.setSizes([508, 660, 320])
        upper.splitterMoved.connect(self._save_splitter_sizes)
        upper.setStretchFactor(0, 0)
        upper.setStretchFactor(1, 1)
        upper.setStretchFactor(2, 0)
        layout.addWidget(upper, 3)

        # ---------- timeline ----------
        timeline_panel = QFrame()
        timeline_panel.setObjectName("assemblePanel")
        timeline_panel.setMinimumHeight(230)
        tl = QVBoxLayout(timeline_panel)
        tl.setContentsMargins(10, 8, 10, 8)
        tl.setSpacing(6)
        tl_header = QHBoxLayout()
        tl_title = QLabel("TIMELINE")
        tl_title.setObjectName("panelTitle")
        tl_title.setMinimumWidth(72)
        tl_header.addWidget(tl_title)
        self.sequence_tabs = QTabBar()
        self.sequence_tabs.setAccessibleName("Sequences")
        self.sequence_tabs.setObjectName("sequenceTabs")
        self.sequence_tabs.setDrawBase(False)
        self.sequence_tabs.setExpanding(False)
        self.sequence_tabs.addTab("Sequence 01")
        self.sequence_tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sequence_tabs.customContextMenuRequested.connect(
            self.sequence_tab_menu)
        self.sequence_tabs.currentChanged.connect(self.switch_sequence)
        tl_header.addWidget(self.sequence_tabs)
        new_sequence = QPushButton("+")
        new_sequence.setFixedWidth(28)
        new_sequence.setToolTip("Create a new sequence")
        new_sequence.clicked.connect(self.add_sequence)
        tl_header.addWidget(new_sequence)
        nest_sequence = QPushButton("Nest")
        nest_sequence.setToolTip("Insert another sequence as a nested clip")
        nest_sequence.clicked.connect(self.insert_nested_sequence)
        nest_sequence.hide()
        tl_header.addWidget(nest_sequence)
        sequence_settings = QPushButton("Settings")
        sequence_settings.setToolTip("Sequence name and shared output settings")
        sequence_settings.clicked.connect(self.open_sequence_settings)
        sequence_settings.hide()
        tl_header.addWidget(sequence_settings)
        tl_header.addWidget(QLabel("Track"))
        self.track_combo = QComboBox()
        self.track_combo.setAccessibleName("Target track")
        self.track_combo.addItem("Video", 0)
        self.track_combo.addItem("Overlay", 1)
        self.track_combo.setToolTip("Target visual track for new media")
        tl_header.addWidget(self.track_combo)
        tl_header.addStretch()
        for text, slot, tip in (
            ("Add Clip", self.add_clip, "Add a video or image clip"),
            ("Add Audio", self.add_audio, "Add an audio clip at the playhead"),
            ("Add Caption", self.add_caption, "Add a caption at the playhead"),
            ("Title", self.add_title, "Add a styled title card at the playhead"),
            ("Cut", self.split_clip,
             "Cut the selected clip at the playhead (S)"),
            ("Auto Edit", self.run_auto_edit,
             "Close gaps, attach narration, add a hook title and transitions"),
            ("Delete", self.delete_clip, "Delete the selected clip (Delete)"),
            ("Ripple Delete", self.ripple_delete,
             "Delete and close the gap (Shift+Delete)"),
        ):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            tl_header.addWidget(button)
            if text == "Title":
                self.btn_title = button
            if text == "Add Clip":
                self.btn_add_clip = button
            if text == "\u2702 Cut":
                self.btn_cut = button
            if text == "\u26a1 Auto Edit":
                self.btn_auto_edit = button
            if text == "Delete":
                self.btn_delete = button
            if text in ("Add Audio", "Add Caption", "Ripple Delete", "Delete"):
                button.hide()
        self.btn_more = QToolButton()
        self.btn_more.setAccessibleName("Timeline tools")
        self.btn_more.setText("Tools")
        self.btn_more.setPopupMode(QToolButton.InstantPopup)
        more_menu = QMenu(self.btn_more)
        more_menu.addAction("Open Source Monitor...", self.open_selected_source)
        more_menu.addAction("Add Audio...", self.add_audio)
        more_menu.addAction("Add Caption...", self.add_caption)
        more_menu.addAction("Ripple Delete", self.ripple_delete)
        more_menu.addSeparator()
        more_menu.addAction("Nest Sequence...", self.insert_nested_sequence)
        more_menu.addAction("Add Adjustment Layer",
                            self.add_adjustment_layer)
        more_menu.addAction("Create Compound Clip",
                            self.create_compound_clip)
        more_menu.addAction("Expand Compound Clip",
                            self.expand_compound_clip)
        more_menu.addAction("Sequence Settings...", self.open_sequence_settings)
        more_menu.addAction("Add Overlay Track", self.add_overlay_track)
        more_menu.addSeparator()
        proxy_menu = more_menu.addMenu("Proxy quality")
        current_proxy = int(
            self.project.settings.get("proxy_width", 540) or 540)
        for label, width in (("360p", 360), ("540p", 540), ("720p", 720)):
            action = proxy_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(width == current_proxy)
            action.triggered.connect(
                lambda checked=False, w=width: self.set_proxy_quality(w))
        more_menu.addSeparator()
        for text, slot in (
            ("Copy", self.copy_clip), ("Paste", self.paste_clip),
            ("Duplicate", self.duplicate_clip),
            ("Transition (all clips)", self.set_transition),
            ("Proxies", self.build_proxies),
            ("Build Composite Preview", self.build_composite_preview),
            ("Edit Caption", self.edit_caption),
            ("Restore Autosave", self.restore_autosave),
        ):
            more_menu.addAction(text, slot)
        more_menu.addAction("Preset Library...", self.open_preset_library)
        more_menu.addAction("Batch Export...", self.batch_export)
        more_menu.addAction("Export all sequences...", self.export_all_sequences)
        more_menu.addAction("Export sequences in parallel...",
                            self.export_sequences_parallel)
        more_menu.addAction("Resume Batch Export...", self.resume_batch_export)
        more_menu.addAction("Export Queue...", self.open_export_queue)
        more_menu.addAction("Export Review Package...", self.export_review_package)
        more_menu.addAction("Bin History...", self.open_bin_history)
        more_menu.addAction(
            "Project Settings History...", self.open_settings_history)
        more_menu.addAction(
            "Export Settings History...", self.export_settings_history)
        more_menu.addAction(
            "Import Settings History...", self.import_settings_history)
        more_menu.addAction(
            "Restore Last Bin State", self.restore_last_bin_state)
        more_menu.addAction("Render farm...", self.open_render_farm)
        more_menu.addAction("Search episodes...", self.open_episode_search)
        more_menu.addAction("Plugins...", self.open_plugin_manager)
        more_menu.addAction("Share review link...", self.share_review_link)
        more_menu.addAction("Review comments...", self.open_review_comments)
        more_menu.addAction("Approve current version...", self.approve_current_version)
        more_menu.addAction("Create version snapshot...", self.create_version_snapshot)
        more_menu.addAction("Project versions...", self.open_version_history)
        more_menu.addAction("Split into 5-minute sequences...", self.split_into_sequences)
        more_menu.addAction("Relink Missing Media...", self.relink_media)
        more_menu.addAction("Curve Editor...", self.edit_curve)
        trim_menu = more_menu.addMenu("Roll / Slip / Slide")
        for text, kind, delta in (
                ("Roll edit point -0.1s  ([)", "roll", -0.1),
                ("Roll edit point +0.1s  (])", "roll", 0.1),
                ("Roll head -0.1s", "roll_head", -0.1),
                ("Roll head +0.1s", "roll_head", 0.1),
                ("Slip source -0.1s  (Alt+[)", "slip", -0.1),
                ("Slip source +0.1s  (Alt+])", "slip", 0.1),
                ("Slide clip -0.1s  (Shift+[)", "slide", -0.1),
                ("Slide clip +0.1s  (Shift+])", "slide", 0.1)):
            trim_menu.addAction(
                text, lambda checked=False, k=kind, d=delta:
                self.apply_edit_op(k, d))
        more_menu.addSeparator()
        more_menu.addAction("Character voices...", self.edit_character_voices)
        more_menu.addAction("Set music bed...", self.choose_music_bed)
        more_menu.addAction("Add SFX at playhead...", self.add_sfx_cue)
        more_menu.addSeparator()
        more_menu.addAction("Recap Copilot...", self.open_agent)
        more_menu.addAction("Quick tour", self.open_tour)
        more_menu.addAction("Assemble help (F1)", self.open_help)
        self.btn_more.setToolTip("Clipboard, proxies, captions and recovery")
        self.btn_more.setMenu(more_menu)
        tl_header.addWidget(self.btn_more)
        tl_header.addSpacing(8)
        self.btn_keyframes = QPushButton("Keys")
        self.btn_keyframes.setCheckable(True)
        self.btn_keyframes.setToolTip(
            "Show the keyframe lane for the selected clip "
            "(click row to add, drag diamond to retime)")
        self.btn_keyframes.toggled.connect(
            lambda checked: self.keyframe_lane.setVisible(bool(checked))
            if hasattr(self, "keyframe_lane") else None)
        tl_header.addWidget(self.btn_keyframes)
        self.btn_snap = QPushButton("Snap")
        self.btn_snap.setCheckable(True)
        self.btn_snap.setChecked(True)
        self.btn_snap.setToolTip("Snap edits to clip edges, markers and playhead")
        self.btn_snap.toggled.connect(self.set_snap)
        tl_header.addWidget(self.btn_snap)
        self.btn_timeline_play = QPushButton("Play")
        self.btn_timeline_play.setToolTip("Play from the playhead")
        self.btn_timeline_play.clicked.connect(self.toggle_playback)
        tl_header.addWidget(self.btn_timeline_play)
        self.btn_fit = QPushButton("Fit")
        self.btn_fit.setToolTip("Fit the whole sequence in the timeline")
        self.btn_fit.clicked.connect(self.fit_timeline)
        tl_header.addWidget(self.btn_fit)
        self.btn_overflow = QToolButton()
        self.btn_overflow.setAccessibleName("More timeline actions")
        self.btn_overflow.setText("\u22ef")
        self.btn_overflow.setToolTip("More timeline actions")
        self.btn_overflow.setPopupMode(QToolButton.InstantPopup)
        overflow = QMenu(self.btn_overflow)
        overflow.addAction("Add clip...", self.add_clip)
        overflow.addAction("Cut at playhead", self.split_clip)
        overflow.addAction("Asset Library...", self.open_asset_library)
        overflow.addAction("AI Auto Edit", self.run_auto_edit)
        overflow.addAction("Classic Auto Edit", self.run_classic_auto_edit)
        overflow.addAction("Delete clip", self.delete_clip)
        overflow.addAction("Add overlay track", self.add_overlay_track)
        overflow.addAction("Show/hide empty tracks",
                           self._toggle_empty_tracks)
        overflow.addAction("Fit sequence (\\)", self.fit_timeline)
        overflow.addAction("Zoom to selection", self.zoom_to_selection)
        overflow.addAction("Close gap at playhead",
                           self.close_gap_at_playhead)
        overflow.addAction("Zoom in", lambda: self.zoom.setValue(
            self.zoom.value() + 15))
        overflow.addAction("Zoom out", lambda: self.zoom.setValue(
            self.zoom.value() - 15))
        overflow.addSeparator()
        overflow.addAction("Toggle snapping", self._toggle_snap_from_menu)
        overflow.addAction("Show/hide Inspector", self._toggle_inspector_from_menu)
        self.btn_overflow.setMenu(overflow)
        tl_header.addWidget(self.btn_overflow)
        zoom_out = QPushButton("-")
        zoom_out.setFixedWidth(26)
        zoom_out.setToolTip("Zoom out")
        zoom_out.clicked.connect(lambda: self.zoom.setValue(int(self.zoom.value() * 0.8)))
        tl_header.addWidget(zoom_out)
        zoom_in = QPushButton("+")
        zoom_in.setFixedWidth(26)
        zoom_in.setToolTip("Zoom in")
        zoom_in.clicked.connect(lambda: self.zoom.setValue(int(self.zoom.value() * 1.25) + 1))
        tl_header.addWidget(zoom_in)
        zoom_label = QLabel("Zoom")
        tl_header.addWidget(zoom_label)
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setAccessibleName("Timeline zoom")
        self.zoom.setRange(5, 800)
        self.zoom.setValue(100)
        self.zoom.setFixedWidth(120)
        self.zoom.setToolTip("Timeline zoom (Ctrl+wheel zooms to cursor, \\ fits)")
        self.zoom.valueChanged.connect(self.on_zoom)
        tl_header.addWidget(self.zoom)
        track_down = QPushButton("V\u2212")
        track_down.setFixedWidth(38)
        track_down.setToolTip("Shorter track rows")
        track_down.clicked.connect(lambda: self.adjust_track_zoom(-8))
        tl_header.addWidget(track_down)
        track_down.hide()
        track_up = QPushButton("V+")
        track_up.setFixedWidth(38)
        track_up.setToolTip("Taller track rows")
        track_up.clicked.connect(lambda: self.adjust_track_zoom(8))
        tl_header.addWidget(track_up)
        track_up.hide()
        add_track = QPushButton("Add Track")
        add_track.setToolTip("Add another overlay track")
        add_track.clicked.connect(self.add_overlay_track)
        add_track.hide()
        tl_header.addWidget(add_track)
        self.btn_inspector_compact = QPushButton("Inspector")
        self.btn_inspector_compact.setCheckable(True)
        self.btn_inspector_compact.setChecked(True)
        self.btn_inspector_compact.setToolTip("Show or hide the Inspector")
        self.btn_inspector_compact.toggled.connect(self.toggle_inspector)
        tl_header.addWidget(self.btn_inspector_compact)
        self.btn_inspector_compact.hide()
        tl.addLayout(tl_header)

        self.canvas = TimelineCanvas(theme=self.theme_name)
        self.canvas.snap_enabled = bool(
            self.project.settings.get("snap_enabled", True))
        if hasattr(self, "btn_snap"):
            self.btn_snap.setChecked(self.canvas.snap_enabled)
        self.canvas.setAccessibleName("Timeline")
        self.canvas.selected.connect(self.on_selected)
        self.canvas.playheadMoved.connect(self.on_playhead)
        self.canvas.editFinished.connect(self.on_canvas_edit)
        self.canvas.mediaDropped.connect(self.on_media_dropped)
        self.canvas.assetDropped.connect(self.on_asset_dropped)
        self.canvas.libraryDropped.connect(self.on_library_dropped)
        self.canvas.trackStateChanged.connect(self.on_track_state)
        self.canvas.trackHeightsChanged.connect(self._fit_timeline_frame)
        for shortcut, slot in (
            ("Space", self.toggle_playback),
            ("J", self.transport_back),
            ("K", self.transport_stop),
            ("L", self.transport_play),
            ("S", self.split_clip),
            ("Ctrl+K", self.split_clip),
            ("\\", self.fit_timeline),
            ("Shift+\\", self.zoom_to_selection),
            ("I", lambda: self.set_in_out("in")),
            ("O", lambda: self.set_in_out("out")),
            ("Alt+X", lambda: self.set_in_out("clear")),
            ("Q", lambda: self.ripple_trim_to_playhead("head")),
            ("W", lambda: self.ripple_trim_to_playhead("tail")),
            ("Delete", self.delete_clip),
            ("Shift+Delete", self.ripple_delete),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+C", self.copy_clip),
            ("Ctrl+V", self.paste_clip),
            ("Ctrl+D", self.duplicate_clip),
            ("Ctrl+A", self.select_all_clips),
            ("M", self.add_marker),
            ("Home", self.go_start),
            ("End", self.go_end),
            (",", lambda: self.step_frame(-1)),
            (".", lambda: self.step_frame(1)),
            ("F1", self.open_help),
            ("[", lambda: self.apply_edit_op("roll", -0.1)),
            ("]", lambda: self.apply_edit_op("roll", 0.1)),
            ("Shift+[", lambda: self.apply_edit_op("slide", -0.1)),
            ("Shift+]", lambda: self.apply_edit_op("slide", 0.1)),
            ("Alt+[", lambda: self.apply_edit_op("slip", -0.1)),
            ("Alt+]", lambda: self.apply_edit_op("slip", 0.1)),
            ("Alt+,", lambda: self.goto_adjacent_keyframe(-1)),
            ("Alt+.", lambda: self.goto_adjacent_keyframe(1)),
        ):
            QShortcut(QKeySequence(shortcut), self,
                      context=Qt.WidgetWithChildrenShortcut,
                      activated=slot)
        scroll = QScrollArea()
        self.timeline_scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        scroll.verticalScrollBar().setSingleStep(6)
        scroll.verticalScrollBar().setPageStep(120)
        scroll.horizontalScrollBar().setSingleStep(6)
        scroll.setWidget(self.canvas)
        scroll.horizontalScrollBar().valueChanged.connect(
            lambda _value: self.canvas._sync_thumbnail_labels())
        self.canvas.zoomRequested.connect(self._zoom_to_cursor)
        self.canvas.scrollRequested.connect(
            lambda dx: scroll.horizontalScrollBar().setValue(
                scroll.horizontalScrollBar().value() + dx))
        scroll.verticalScrollBar().valueChanged.connect(
            lambda _value: self.canvas._sync_thumbnail_labels())
        tl.addWidget(scroll, 1)
        self.keyframe_lane = KeyframeLane()
        self.keyframe_lane.setVisible(False)
        self.keyframe_lane.editFinished.connect(self.on_canvas_edit)
        self.keyframe_lane.seekRequested.connect(self._seek_to)
        tl.addWidget(self.keyframe_lane)
        self.timeline_frame = timeline_panel
        layout.addWidget(timeline_panel, 3)

        footer = QHBoxLayout()
        self.lbl_status_msg = QLabel("Ready")
        self.lbl_status_msg.setObjectName("assembleHint")
        footer.addWidget(self.lbl_status_msg)
        footer.addSpacing(18)
        shortcuts = QLabel(
            "Space Play | J/K/L | S/Ctrl+K Split | Ctrl+wheel Zoom | \\ Fit | I/O Range | "
            "Shift+Del Ripple | Ctrl+Alt+1-4 Workspaces | F1 Help")
        shortcuts.setObjectName("assembleHint")
        footer.addWidget(shortcuts)
        footer.addStretch()
        self.lbl_sequence_status = QLabel("0 clips | 00:00:00:00 | 30 fps")
        self.lbl_sequence_status.setObjectName("assembleHint")
        footer.addWidget(self.lbl_sequence_status)
        layout.addLayout(footer)
        self.canvas.actionRequested.connect(self._on_canvas_action)
        self.canvas.statusMessage.connect(self.lbl_status_msg.setText)
        self.canvas.trackHeightsChanged.connect(self.on_track_heights_changed)
        self._update_history_buttons()

    @staticmethod
    def _fingerprint(segments):
        return tuple(
            (seg.visual.file, seg.visual.start, seg.visual.end, seg.audio.file)
            for seg in segments)

    def _find_semantic_shots(self):
        from core.semantic.indexer import build_semantic_index
        from core.semantic.operations import find_entity_shots
        query = self.semantic_input.text().strip()
        self.semantic_results.clear()
        if not query:
            return
        index = build_semantic_index(
            getattr(self, "_semantic_source", None) or self.project)
        self.semantic_beats.clear()
        for beat in index.beats:
            item = QListWidgetItem(
                f"{beat.id}  shots={len(beat.shot_ids)}  {beat.summary[:38]}")
            item.setData(Qt.UserRole, beat.id)
            self.semantic_beats.addItem(item)
        shots = find_entity_shots(index, query)
        for shot in shots:
            item = QListWidgetItem(
                f"{shot.start:.1f}s\u2013{shot.end:.1f}s  {shot.description[:54]}")
            item.setData(Qt.UserRole, shot.start)
            item.setData(Qt.UserRole + 1, shot.id)
            self.semantic_results.addItem(item)
        if not shots:
            self.semantic_results.addItem("No matching shots")

    def _select_beat(self, item):
        self._semantic_beat_id = str(item.data(Qt.UserRole) or "")

    def _selected_beat(self, index):
        beat_id = getattr(self, "_semantic_beat_id", "")
        if beat_id:
            explicit = next(
                (item for item in index.beats if item.id == beat_id), None)
            if explicit is not None:
                return explicit
        shot_id = getattr(self, "_semantic_shot_id", "")
        beat = next((item for item in index.beats
                     if shot_id in item.shot_ids), None)
        return beat or (index.beats[0] if index.beats else None)

    def _beat_segment_ids(self):
        from core.semantic.indexer import build_semantic_index
        source = getattr(self, "_semantic_source", None) or self.project
        index = build_semantic_index(source)
        beat = self._selected_beat(index)
        if beat is None:
            return []
        return [shot_id.replace("shot_", "") for shot_id in beat.shot_ids]

    def _build_agent_plan(self):
        from core.semantic.indexer import build_semantic_index
        from core.semantic.planner import build_plan
        source = getattr(self, "_semantic_source", None) or self.project
        index = build_semantic_index(source)
        try:
            translator = None
            if "translate" in self.plan_input.text().lower():
                from core.ai.script import get_provider
                translator = get_provider(
                    str(self.project.settings.get("llm", "mock")),
                    model=self.project.settings.get("model"),
                    base_url=self.project.settings.get("api_base_url"))
            plan = build_plan(
                source, index, self.plan_input.text(),
                provider=str(self.project.settings.get("tts_provider", "edge")),
                translator=translator)
        except Exception as exc:
            self.semantic_preview.setPlainText(f"Plan error: {exc}")
            return
        self._agent_plan = plan
        self.plan_list.clear()
        for step in plan.steps:
            item = QListWidgetItem(
                f"{step.operation.kind} · {step.operation.target} · "
                f"{step.cost:.4f}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if step.selected else Qt.Unchecked)
            item.setData(Qt.UserRole, step.operation.id)
            self.plan_list.addItem(item)
        self.semantic_preview.setPlainText("\n".join(plan.preview_lines()))

    def _apply_agent_plan(self):
        from core.semantic.plan import record_plan
        plan = getattr(self, "_agent_plan", None)
        if plan is None:
            self.semantic_preview.setPlainText("Build a plan first.")
            return
        chosen = []
        for index in range(self.plan_list.count()):
            item = self.plan_list.item(index)
            if item.checkState() == Qt.Checked:
                chosen.append(item.data(Qt.UserRole))
        kinds = {self.plan_list.item(index).data(Qt.UserRole)
                 for index in range(self.plan_list.count())
                 if self.plan_list.item(index).checkState() == Qt.Checked}
        short_ids = {step.operation.id for step in plan.steps
                     if step.operation.kind == "render_short"}
        if short_ids & kinds:
            from core.semantic.plan import apply_plan
            result = apply_plan(
                self.project, plan, chosen,
                short_callback=self._short_from_beat)
            record_plan(self.project, plan)
            self._touch()
            self.lbl_status_msg.setText(
                f"Plan Shorts started for {len(result.applied)} beat(s)")
            return
        self.undo_stack.do(
            ApplyPlan(plan, self.project, chosen), self.timeline)
        record_plan(self.project, plan)
        self._touch()
        self._refresh_inspector()
        self.lbl_status_msg.setText(
            f"Plan applied: {len(chosen) or len(plan.steps)} step(s); "
            "Ctrl+Z undoes the plan")

    def register_wasm_plugin(self, plugin_id, wasm_path, params=None):
        self._wasm_plugins[plugin_id] = wasm_path
        self._wasm_param_schemas[plugin_id] = dict(params or {})
        for index in range(self.wasm_effect_combo.count()):
            if self.wasm_effect_combo.itemData(index) == wasm_path:
                return
        self.wasm_effect_combo.addItem(plugin_id, wasm_path)
        self.wasm_effect_combo.setCurrentIndex(
            self.wasm_effect_combo.count() - 1)
        self._rebuild_wasm_params()

    def _rebuild_wasm_params(self, *_args):
        while self.wasm_param_form.rowCount():
            self.wasm_param_form.removeRow(0)
        self._wasm_param_widgets = {}
        plugin_id = self.wasm_effect_combo.currentText()
        schema = self._wasm_param_schemas.get(plugin_id, {})
        for key, spec in schema.items():
            spec = spec or {}
            kind = spec.get("type", "number")
            if kind == "boolean":
                widget = QCheckBox()
                widget.setChecked(bool(spec.get("default", False)))
            elif kind == "integer":
                widget = QSpinBox()
                widget.setRange(int(spec.get("min", -1000000)),
                                int(spec.get("max", 1000000)))
                widget.setValue(int(spec.get("default", 0)))
            elif kind == "string":
                widget = QLineEdit(str(spec.get("default", "")))
            else:
                widget = QDoubleSpinBox()
                widget.setDecimals(3)
                widget.setRange(float(spec.get("min", -1000000)),
                                float(spec.get("max", 1000000)))
                widget.setSingleStep(0.05)
                widget.setValue(float(spec.get("default", 0.0)))
            self._wasm_param_widgets[key] = (kind, widget)
            self.wasm_param_form.addRow(key, widget)
        self._refresh_wasm_presets(plugin_id)

    def _wasm_param_values(self):
        values = {}
        for key, (kind, widget) in self._wasm_param_widgets.items():
            if kind == "boolean":
                values[key] = widget.isChecked()
            elif kind == "string":
                values[key] = widget.text()
            elif kind == "integer":
                values[key] = widget.value()
            else:
                values[key] = widget.value()
        return values

    def _refresh_wasm_presets(self, plugin_id):
        from core.plugins.presets import PresetStore
        self.wasm_preset_combo.blockSignals(True)
        self.wasm_preset_combo.clear()
        self.wasm_preset_combo.addItem("No preset", "")
        for name in PresetStore().names(plugin_id):
            self.wasm_preset_combo.addItem(name, name)
        self.wasm_preset_combo.blockSignals(False)

    def _save_wasm_preset(self):
        plugin_id = self.wasm_effect_combo.currentText()
        if not plugin_id:
            return
        name, ok = QInputDialog.getText(self, "Save preset", "Preset name:")
        if not ok or not name.strip():
            return
        from core.plugins.params import validate_params
        from core.plugins.presets import PresetStore
        try:
            values = validate_params(
                self._wasm_param_schemas.get(plugin_id, {}),
                self._wasm_param_values())
            PresetStore().save(plugin_id, name.strip(), values)
        except ValueError as exc:
            self.lbl_status_msg.setText(f"Preset error: {exc}")
            return
        self._refresh_wasm_presets(plugin_id)
        index = self.wasm_preset_combo.findData(name.strip())
        if index >= 0:
            self.wasm_preset_combo.setCurrentIndex(index)
        self.lbl_status_msg.setText(f"Preset saved: {name.strip()}")

    def _rename_wasm_preset(self):
        plugin_id = self.wasm_effect_combo.currentText()
        old = str(self.wasm_preset_combo.currentData() or "")
        if not plugin_id or not old:
            return
        name, ok = QInputDialog.getText(
            self, "Rename preset", "New preset name:", text=old)
        if not ok or not name.strip() or name.strip() == old:
            return
        from core.plugins.presets import PresetStore
        store = PresetStore()
        values = store.load(plugin_id, old)
        store.save(plugin_id, name.strip(), values)
        store.delete(plugin_id, old)
        self._refresh_wasm_presets(plugin_id)
        index = self.wasm_preset_combo.findData(name.strip())
        if index >= 0:
            self.wasm_preset_combo.setCurrentIndex(index)
        self.lbl_status_msg.setText(f"Preset renamed: {name.strip()}")

    def _delete_wasm_preset(self):
        plugin_id = self.wasm_effect_combo.currentText()
        name = str(self.wasm_preset_combo.currentData() or "")
        if not plugin_id or not name:
            return
        answer = QMessageBox.question(
            self, "Delete preset", f"Delete preset {name!r}?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        from core.plugins.presets import PresetStore
        PresetStore().delete(plugin_id, name)
        self._refresh_wasm_presets(plugin_id)
        self.lbl_status_msg.setText(f"Preset deleted: {name}")

    def _apply_wasm_preset(self, _index):
        name = str(self.wasm_preset_combo.currentData() or "")
        plugin_id = self.wasm_effect_combo.currentText()
        if not name or not plugin_id:
            return
        from core.plugins.presets import PresetStore
        values = PresetStore().load(plugin_id, name)
        for key, value in values.items():
            entry = self._wasm_param_widgets.get(key)
            if entry is None:
                continue
            kind, widget = entry
            if kind == "boolean":
                widget.setChecked(bool(value))
            elif kind == "string":
                widget.setText(str(value))
            elif kind == "integer":
                widget.setValue(int(value))
            else:
                widget.setValue(float(value))

    def _apply_wasm_effect(self):
        wasm_path = str(self.wasm_effect_combo.currentData() or "")
        if not wasm_path:
            self.lbl_status_msg.setText("Load a WASM plugin first")
            return
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            self.lbl_status_msg.setText("Select a video clip first")
            return
        try:
            from core.plugins.params import validate_params
            plugin_id = self.wasm_effect_combo.currentText()
            effect_params = validate_params(
                self._wasm_param_schemas.get(plugin_id, {}),
                self._wasm_param_values())
        except ValueError as exc:
            self.lbl_status_msg.setText(f"WASM parameters invalid: {exc}")
            return
        from core.plugins.wasm import WasmSandbox
        try:
            result = WasmSandbox(wasm_path).call({
                "clip": {
                    "id": clip.id, "name": clip.name,
                    "duration": clip.duration,
                    "effects": dict(clip.effects)},
                "effect": effect_params})
            effects = result.get("effects")
            if not isinstance(effects, dict):
                raise ValueError("plugin returned no effects object")
            allowed = ("brightness", "contrast", "saturation",
                       "fade_in", "fade_out", "scale",
                       "position_x", "position_y")
            after = dict(clip.effects)
            for key in allowed:
                if key in effects:
                    after[key] = float(effects[key])
        except Exception as exc:
            self.lbl_status_msg.setText(f"WASM effect failed: {exc}")
            return
        before_effects = dict(clip.effects)
        self.undo_stack.do(
            SetClipEffects(clip.id, before_effects, after), self.timeline)
        self._touch()
        self.canvas.update()
        self._refresh_inspector()
        applied = ", ".join(f"{key}={after[key]}" for key in allowed
                            if after.get(key) != before_effects.get(key))
        self.lbl_status_msg.setText(
            f"WASM effect applied ({applied or 'no change'}); Ctrl+Z undoes")

    def open_render_farm(self):
        self._store_active_sequence()
        folder = QFileDialog.getExistingDirectory(
            self, "Render farm output folder")
        if not folder:
            return
        lan = QMessageBox.question(
            self, "Render farm network",
            "Allow workers on the local network to connect?\n\n"
            "This exposes a token-authenticated job queue on the LAN.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        tls = QMessageBox.question(
            self, "Render farm TLS",
            "Require TLS for worker connections?\n\n"
            "You must copy cert.pem to each worker and pass --ca.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        from core.render.distributed import (
            RenderCoordinator, validate_jobs_media,
        )
        try:
            validate_jobs_media(jobs)
        except ValueError as exc:
            QMessageBox.warning(
                self, "Render farm media",
                f"{exc}\n\nUse a shared drive or UNC path that every "
                "worker can read.")
            return
        coordinator = RenderCoordinator(
            host="0.0.0.0" if lan == QMessageBox.Yes else "127.0.0.1",
            tls=tls == QMessageBox.Yes,
            results_dir=folder,
            state_path=os.path.join(
                __import__("core.paths", fromlist=["data_dir"]).data_dir(),
                "render_farm", "jobs.json"))
        try:
            url = coordinator.start()
            for sequence_id, data in self.sequence_store.items():
                timeline = Timeline.from_dict(data.get("timeline", {}))
                if not timeline.clips:
                    continue
                name = "".join(
                    ch if ch.isalnum() or ch in " -_" else "_"
                    for ch in data.get("name", sequence_id)).strip()
                coordinator.add_job({
                    "output": os.path.join(
                        folder, f"{name or sequence_id}.mp4"),
                    "settings": dict(data.get("settings", {})),
                    "timeline": timeline.to_dict(),
                })
            RenderFarmDialog(coordinator, url, self).exec()
        finally:
            coordinator.stop()

    def open_episode_search(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Episodes", "Save the project first.")
            return
        from core.semantic.episode_index import EpisodeIndex
        index = EpisodeIndex()
        index.index_folder(os.path.dirname(self.project_path))
        dialog = EpisodeSearchDialog(index, self)
        dialog.openRequested.connect(self.projectOpenRequested.emit)
        dialog.exec()
        index.close()

    def open_plugin_manager(self):
        root = os.path.join(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))), "plugins")
        dialog = PluginManagerDialog(root, self)
        dialog.wasmLoaded.connect(self.register_wasm_plugin)
        dialog.exec()

    def open_review_comments(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Review", "Save the project before adding comments.")
            return
        from core.editor.review import ReviewStore
        ReviewDialog(
            ReviewStore(self.project_path), self.canvas.playhead,
            self).exec()

    def approve_current_version(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Review", "Save the project before approving.")
            return
        from core.editor.review import ReviewStore
        from core.editor.versions import VersionStore
        reviewer, ok = QInputDialog.getText(
            self, "Approve version", "Reviewer name:")
        if not ok:
            return
        self.sync_to_project()
        meta = VersionStore(self.project_path).create(
            self.project, "approved")
        ReviewStore(self.project_path).approve(
            meta["id"], "approved", reviewer.strip() or "reviewer")
        self.lbl_status_msg.setText(f"Version approved: {meta['id']}")

    def create_version_snapshot(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Versions", "Save the project before creating a version.")
            return
        from core.editor.versions import VersionStore
        label, ok = QInputDialog.getText(
            self, "Create version", "Version label:")
        if not ok:
            return
        self.sync_to_project()
        store = VersionStore(self.project_path)
        meta = store.create(self.project, label.strip() or "manual")
        self.lbl_status_msg.setText(f"Version created: {meta['id']}")

    def open_version_history(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Versions", "Save the project before viewing versions.")
            return
        from core.editor.review import ReviewStore
        from core.editor.versions import VersionStore
        store = VersionStore(self.project_path)
        versions = store.list()
        for version in versions:
            try:
                version["payload"] = store.payload(version["id"])
            except (OSError, ValueError):
                version["payload"] = {}
        if not versions:
            QMessageBox.information(
                self, "Versions", "No saved versions.")
            return
        dialog = VersionHistoryDialog(
            versions, ReviewStore(self.project_path).approvals(),
            self.project.to_dict(), self)
        if dialog.exec() != QDialog.Accepted or not dialog.selected_id:
            return
        answer = QMessageBox.question(
            self, "Restore version",
            "Restore this version? A safety snapshot of the current "
            "project will be created first.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        from core.editor.versions import VersionStore
        from core.project import Project, save_project
        store = VersionStore(self.project_path)
        store.create(self.project, "before restore")
        restored = Project.from_dict(store.payload(dialog.selected_id))
        self.set_project(restored, self.project_path)
        save_project(restored, self.project_path)
        self.lbl_status_msg.setText(
            f"Restored version {dialog.selected_id}")

    def open_plan_history(self):
        plans = self.project.settings.get("agent_plans", [])
        if not plans:
            QMessageBox.information(
                self, "Agent plan history", "No recorded plans.")
            return
        PlanHistoryDialog(plans, self).exec()

    def _short_from_beat(self, beat_id=None):
        from core.semantic.indexer import build_semantic_index
        source = getattr(self, "_semantic_source", None) or self.project
        index = build_semantic_index(source)
        if isinstance(beat_id, str) and beat_id:
            beat = next((item for item in index.beats
                         if item.id == beat_id), None)
        else:
            beat = self._selected_beat(index)
        if beat is None or not beat.shot_ids:
            self.lbl_status_msg.setText("No semantic beat selected")
            return
        bounds = []
        for shot in index.shots:
            if shot.id in beat.shot_ids:
                bounds.append((shot.start, shot.end))
        if not bounds:
            self.lbl_status_msg.setText("Beat has no time range")
            return
        start = min(item[0] for item in bounds)
        end = max(item[1] for item in bounds)
        short = Timeline(name=f"Short {beat.id}")
        for clip in self.timeline.clips:
            left = max(start, clip.start)
            right = min(end, clip.end)
            if right <= left:
                continue
            item = TimelineClip.from_dict(clip.to_dict())
            offset = left - clip.start
            item.start = left - start
            item.duration = right - left
            if item.media_type != "image":
                item.in_point = clip.in_point + offset
            short.add(item)
        if not short.clips:
            self.lbl_status_msg.setText("No clips in this beat")
            return
        base = (os.path.dirname(self.project_path)
                if self.project_path else os.getcwd())
        folder = os.path.join(base, "shorts")
        os.makedirs(folder, exist_ok=True)
        output = os.path.join(folder, f"short_{beat.id}.mp4")
        settings = dict(self.project.settings)
        settings.update({"width": 1080, "height": 1920})
        worker = ShortRenderWorker(short, output, settings, self)
        worker.done.connect(self._short_done)
        worker.failed.connect(self._short_failed)
        worker.finished.connect(self._short_finished)
        self._short_worker = worker
        self.btn_short_beat.setEnabled(False)
        self.lbl_status_msg.setText(f"Rendering {beat.id} as a Short...")
        worker.start()

    def _short_done(self, path):
        try:
            from core.trust.disclosure import write_sidecar
            from core.trust.embed import embed_disclosure
            write_sidecar(self.project, path, self.project_path)
            embed_disclosure(self.project, path)
        except Exception:
            pass
        self.lbl_status_msg.setText(f"Short rendered: {path}")

    def _short_failed(self, message):
        self.lbl_status_msg.setText(f"Short failed: {message}")

    def _short_finished(self):
        self.btn_short_beat.setEnabled(True)
        worker = getattr(self, "_short_worker", None)
        self._short_worker = None
        if worker is not None:
            worker.deleteLater()

    def _outdated_segment_ids(self):
        return [str(segment.id) for segment in self.project.segments
                if getattr(segment, "voice_outdated", False)
                and str(segment.narration or "").strip()]

    def _regenerate_outdated_voice(self):
        ids = self._outdated_segment_ids()
        if not ids:
            self.lbl_status_msg.setText("No voice-outdated segments")
            return
        self._start_voice_generation(ids)

    def _regenerate_beat_voice(self):
        self._start_voice_generation(self._beat_segment_ids())

    def _start_voice_generation(self, ids):
        if not ids:
            self.lbl_status_msg.setText("No beat segments to regenerate")
            return
        if getattr(self, "_voice_worker", None) is not None:
            return
        base = (os.path.dirname(self.project_path)
                if self.project_path else os.getcwd())
        output_dir = os.path.join(base, "narration")
        self._voice_before_audio = {
            str(segment.id): {
                "file": segment.audio.file,
                "duration": segment.audio.duration,
                "outdated": segment.voice_outdated}
            for segment in self.project.segments
            if str(segment.id) in {str(value) for value in ids}}
        self._voice_before_clips = copy.deepcopy(self.timeline.clips)
        self._voice_ids = list(ids)
        worker = NarrationRegenWorker(self.project, ids, output_dir, self)
        worker.ready.connect(self._voice_ready)
        worker.failed.connect(self._voice_failed)
        worker.finished.connect(self._voice_finished)
        self._voice_worker = worker
        self.btn_regenerate_voice.setEnabled(False)
        self.btn_regen_outdated.setEnabled(False)
        self.lbl_status_msg.setText(
            f"Regenerating voice for {len(ids)} segment(s)...")
        worker.start()

    def _voice_ready(self, results):
        before_audio = getattr(self, "_voice_before_audio", {})
        for segment_id, data in results.items():
            segment = next(
                (item for item in self.project.segments
                 if str(item.id) == str(segment_id)), None)
            if segment is None:
                continue
            clip = next(
                (item for item in self.timeline.clips
                 if item.role == "audio"
                 and (item.name == f"Narration {segment_id}"
                      or item.source_path == before_audio.get(
                          str(segment_id), {}).get("file"))), None)
            if clip is not None:
                clip.source_path = data["file"]
                clip.duration = float(data["duration"])
                continue
            visual = next(
                (item for item in self.timeline.clips
                 if item.role == "video" and item.track == 0
                 and (getattr(item.original_segment, "id", None)
                      == segment.id
                      or item.name == f"Scene {segment.id}")), None)
            if visual is not None:
                self.timeline.add(TimelineClip(
                    source_path=data["file"], start=visual.start,
                    duration=float(data["duration"]), track=2,
                    media_type="audio", name=f"Narration {segment_id}",
                    role="audio", linked_audio=data["file"]))
        after_audio = {
            str(segment.id): {
                "file": segment.audio.file,
                "duration": segment.audio.duration,
                "outdated": segment.voice_outdated}
            for segment in self.project.segments
            if str(segment.id) in results}
        self.undo_stack.do(ReplaceVoice(
            self.project, list(results), getattr(self, "_voice_before_audio", {}),
            after_audio, getattr(self, "_voice_before_clips", []),
            copy.deepcopy(self.timeline.clips)), self.timeline)
        self.canvas.set_timeline(self.timeline)
        self._touch()
        self.refresh_preview()
        self._refresh_inspector()
        self.lbl_status_msg.setText(
            f"Regenerated voice for {len(results)} segment(s)")

    def _voice_failed(self, message):
        self.lbl_status_msg.setText(f"Voice regeneration failed: {message}")

    def _voice_finished(self):
        self.btn_regenerate_voice.setEnabled(True)
        self.btn_regen_outdated.setEnabled(True)
        worker = getattr(self, "_voice_worker", None)
        self._voice_worker = None
        if worker is not None:
            worker.deleteLater()

    def _open_semantic_shot(self, item):
        start = item.data(Qt.UserRole)
        if start is None:
            return
        start = float(start)
        self._semantic_shot_id = str(item.data(Qt.UserRole + 1) or "")
        self._semantic_beat_id = ""
        clip = next(
            (item for item in self.timeline.clips
             if item.role == "video" and item.track == 0
             and item.start <= start < item.end), None)
        if clip is not None:
            self.selected_id = clip.id
            self.canvas.selected_id = clip.id
            self.canvas.selected_ids = {clip.id}
            self._refresh_inspector()
        self.canvas.playhead = start
        self.on_playhead(start)
        self.canvas.update()

    def _preview_beat_change(self):
        from core.semantic.indexer import build_semantic_index
        from core.semantic.protocol import narration_operation
        source = getattr(self, "_semantic_source", None) or self.project
        index = build_semantic_index(source)
        text = self.semantic_narration.text().strip()
        if not index.beats or not text:
            self.semantic_preview.setPlainText(
                "Enter narration and find a shot first.")
            return
        beat = self._selected_beat(index)
        if beat is None:
            self.semantic_preview.setPlainText("No semantic beat available.")
            return
        provider = str(self.project.settings.get("tts_provider", "edge"))
        rate = float(self.project.settings.get(
            "tts_cost_per_million_chars", 0.0) or 0.0)
        operation = narration_operation(
            source, index, beat.id, text, provider, rate)
        lines = [f"Beat: {beat.id}  shots={len(beat.shot_ids)}"]
        lines.extend(operation.preview_lines())
        self.semantic_preview.setPlainText("\n".join(lines))

    def _apply_beat_change(self):
        from core.semantic.indexer import build_semantic_index
        from core.semantic.plan import AgentPlan, PlanStep, record_plan
        from core.semantic.protocol import narration_operation
        source = getattr(self, "_semantic_source", None) or self.project
        index = build_semantic_index(source)
        text = self.semantic_narration.text().strip()
        if not index.beats or not text:
            self.semantic_preview.setPlainText(
                "Enter narration and find a shot first.")
            return
        beat = self._selected_beat(index)
        if beat is None:
            self.semantic_preview.setPlainText("No semantic beat available.")
            return
        provider = str(self.project.settings.get("tts_provider", "edge"))
        rate = float(self.project.settings.get(
            "tts_cost_per_million_chars", 0.0) or 0.0)
        operation = narration_operation(
            source, index, beat.id, text, provider, rate)
        if not operation.affected:
            self.semantic_preview.setPlainText("No segments matched this beat.")
            return
        self.undo_stack.do(
            SetNarration(operation.affected, operation.before, text,
                         project=self.project), self.timeline)
        record_plan(self.project, AgentPlan(
            intent=f"Replace narration for {beat.id}",
            steps=[PlanStep(operation)]))
        self._touch()
        self._refresh_inspector()
        self.lbl_status_msg.setText(
            f"Applied narration to {len(operation.affected)} segment(s); Ctrl+Z undoes")
        self._preview_beat_change()

    def attach_activity_panel(self, panel):
        panel.setParent(self)
        index = self.inspector_tabs.insertTab(0, panel, "Activity")
        self._activity_tab = panel
        self.inspector_tabs.setCurrentIndex(
            min(1, self.inspector_tabs.count() - 1))
        return index

    def set_project(self, project, project_path=None):
        self.project = project
        self._semantic_source = copy.deepcopy(project)
        if project_path:
            self.project_path = project_path
        self.timeline = Timeline.from_project(project)
        self._preview_timeline_cache = None
        self._initialize_sequences(project)
        self._canonical_fingerprint = repr(self.timeline.to_dict().get("clips"))
        self._start_preset_sync_watch()
        self._preview_dirty = True
        if self._preview_video and os.path.exists(self._preview_video):
            try:
                os.remove(self._preview_video)
            except OSError:
                pass
        self._preview_video = None
        self._preview_fingerprint = None
        self.selected_id = None
        self.canvas.selected_id = None
        self.canvas.selected_ids.clear()
        self._dirty = False
        self.lbl_project_name.setText(project.name or "Untitled")
        self.lbl_save_state.setText("Saved")
        try:
            from core.quality.pipeline import progress_text
            self.lbl_pipeline.setText(progress_text(project))
        except Exception:
            self.lbl_pipeline.setText("")
        self._frame_cache.clear()
        self._image_cache = {}
        self._prefetch_frames.clear()
        self._prefetch_worker = None
        self._segments_fingerprint = self._fingerprint(project.segments)
        self._start_proxy_build()
        QTimer.singleShot(0, self._refresh_proxy_status)
        self.canvas.default_transition = float(
            project.settings.get("crossfade", 0.0) or 0.0)
        width = int(project.settings.get("width", 1080))
        height = int(project.settings.get("height", 1920))
        fps = int(project.settings.get("fps", 30) or 30)
        self.lbl_format.setText(f"{width} x {height} | {fps} fps")
        self.lbl_aspect.setText(
            "9:16" if height > width else ("16:9" if width > height else "1:1"))
        self.canvas.set_timeline(self.timeline)
        self._peak_cache.clear()
        self._populate_media_bin(project.segments)
        self.media_bin.set_used(
            {clip.source_path for clip in self.timeline.clips
             if clip.source_path})
        self.refresh_bin_combo()
        self._refresh_inspector()
        self.refresh_caption_list()
        saved_name = str(project.settings.get("assemble_workspace", "Edit"))
        saved_workspace = next(
            (index for index in range(self.workspace_tabs.count())
             if self.workspace_tabs.tabText(index) == saved_name), 0)
        if saved_workspace > 0:
            self.workspace_tabs.blockSignals(True)
            self.workspace_tabs.setCurrentIndex(saved_workspace)
            self.workspace_tabs.blockSignals(False)
            self.apply_workspace(saved_workspace)
        self._load_timeline_thumbnails()
        self._restore_splitter_sizes()
        if float(self.timeline.duration) > 120:
            QTimer.singleShot(0, self.fit_timeline)
        self.refresh_preview()
        offline = missing_files(self.timeline)
        pending_exports = (load_export_queue(self.project_path)
                           if self.project_path else [])
        if offline:
            self.lbl_status_msg.setText(
                f"{len(offline)} media file(s) offline - Tools > Relink Missing Media")
        elif pending_exports:
            self.lbl_status_msg.setText(
                f"{len(pending_exports)} queued export(s) - Tools > Resume Batch Export")
            if os.environ.get("ANIME_NO_RECOVERY_PROMPT") != "1":
                QTimer.singleShot(800, self.offer_resume_batch)

    def offer_resume_batch(self):
        if not self.project_path or self._render_worker is not None:
            return
        jobs = load_export_queue(self.project_path)
        if not jobs:
            return
        answer = QMessageBox.question(
            self, "Resume batch export",
            f"{len(jobs)} export job(s) are still queued.\n\n"
            "Resume the batch now?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            self.resume_batch_export()
        if self.project_path:
            crashed = crashed_session(self.project_path)
            mark_session_started(self.project_path)
            if crashed:
                self._crashed_session = crashed
                if os.environ.get("ANIME_NO_RECOVERY_PROMPT") != "1":
                    QTimer.singleShot(600, self.offer_recovery)

    def offer_recovery(self):
        if not self.project_path or not recovery_candidates(self.project_path):
            return
        answer = QMessageBox.question(
            self, "Recover project",
            "The previous session did not close cleanly.\n\n"
            "Restore the newest autosave?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            self.restore_autosave()

    def relink_media(self):
        missing = missing_files(self.timeline)
        if not missing:
            QMessageBox.information(
                self, "Relink media", "No missing media in this timeline.")
            return
        from ui.dialogs.shell_dialogs import RelinkDialog
        dialog = RelinkDialog(missing, theme=self.theme_name, parent=self)
        if dialog.exec() != QDialog.Accepted:
            self.lbl_status_msg.setText(
                f"{len(missing)} media file(s) kept offline")
            return
        mapping = dialog.mapping()
        if not mapping:
            self.lbl_status_msg.setText(
                f"{len(missing)} media file(s) still offline")
            return
        before = copy.deepcopy(self.timeline.clips)
        changed = apply_mapping(self.timeline, mapping)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Relink media"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._load_timeline_thumbnails()
        self.refresh_preview()
        self._refresh_inspector()
        remaining = missing_files(self.timeline)
        self.lbl_status_msg.setText(
            f"Relinked {changed} path(s)"
            + (f"; {len(remaining)} still missing" if remaining else ""))

    def _thumb_cache_path(self, source, seconds):
        import hashlib
        if not self.project_path:
            return ""
        key = (os.path.abspath(source), os.path.getmtime(source)
               if os.path.exists(source) else 0, round(float(seconds), 3))
        digest = hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:20]
        folder = os.path.join(
            os.path.dirname(os.path.abspath(self.project_path)),
            ".anime_ai_studio", "thumbnails")
        return os.path.join(folder, digest + ".png")

    def _load_timeline_thumbnails(self):
        requests = []
        seen = set()
        for clip in self.timeline.clips:
            if (clip.role == "audio" or clip.media_type != "video"
                    or not clip.source_path
                    or not os.path.exists(clip.source_path)):
                continue
            key = (clip.source_path, round(clip.in_point, 2))
            if key in self.canvas.thumbnails or key in seen:
                continue
            cache_path = self._thumb_cache_path(
                clip.source_path, clip.in_point)
            if cache_path and os.path.exists(cache_path):
                cached = QPixmap(cache_path)
                if not cached.isNull():
                    self.canvas.thumbnails[key] = cached
                    continue
            seen.add(key)
            requests.append((clip.source_path, clip.in_point))
        if not requests:
            self.canvas.update()
            return
        # Do not launch hundreds of FFmpeg thumbnail jobs while a large
        # project is opening. The readable initial window needs only a subset.
        requests = requests[:16]
        worker = TimelineThumbnailWorker(requests, self)
        worker.ready.connect(self._timeline_thumb_ready)
        worker.finished.connect(worker.deleteLater)
        self._thumb_worker = worker
        worker.start()

    def _timeline_thumb_ready(self, source, seconds, image):
        pixmap = QPixmap.fromImage(image)
        if not pixmap.isNull():
            self.canvas.thumbnails[(source, round(seconds, 2))] = pixmap
            cache_path = self._thumb_cache_path(source, seconds)
            if cache_path:
                try:
                    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                    pixmap.save(cache_path, "PNG")
                except OSError:
                    pass
            # Coalesce repaints instead of repainting once per thumbnail.
            if not hasattr(self, "_thumb_repaint_timer"):
                self._thumb_repaint_timer = QTimer(self)
                self._thumb_repaint_timer.setSingleShot(True)
                self._thumb_repaint_timer.setInterval(80)
                self._thumb_repaint_timer.timeout.connect(
                    lambda: (self.canvas._sync_thumbnail_labels(),
                             self.canvas.update()))
            self._thumb_repaint_timer.start()

    def _update_media_empty(self):
        if not hasattr(self, "lbl_media_empty"):
            return
        visible = any(not self.media_bin.item(i).isHidden()
                      for i in range(self.media_bin.count()))
        if self.media_bin.count() == 0:
            self.lbl_media_empty.setText(
                "No media yet.\nUse Import to add video, audio, or images.")
        else:
            self.lbl_media_empty.setText(
                "No items in this filter.\nChoose another library tab.")
        self.lbl_media_empty.setVisible(not visible)

    def update_media_details(self, item):
        if item is None:
            self.media_details.setText("Select media to see details.")
            return
        meta = item.data(Qt.UserRole + 1) or {}
        path = item.data(Qt.UserRole) or ""
        if not meta.get("probed") and meta.get("kind") in ("videos", "audio"):
            try:
                info = MediaCache().probe(path)
                meta.update({
                    "duration": float(info.get("duration", 0) or 0),
                    "fps": float(info.get("fps", 0) or 0),
                    "has_audio": bool(info.get("has_audio")),
                    "probed": True,
                })
                width = int(info.get("width", 0) or 0)
                height = int(info.get("height", 0) or 0)
                if width and height:
                    meta["resolution"] = f"{width} x {height}"
                item.setData(Qt.UserRole + 1, meta)
            except Exception:
                pass
        kind = str(meta.get("kind", "video")).title()
        parts = [kind]
        if meta.get("resolution"):
            parts.append(str(meta["resolution"]))
        if meta.get("fps"):
            parts.append(f"{float(meta['fps']):.2f} fps")
        if meta.get("duration"):
            parts.append(f"{float(meta['duration']):.1f}s")
        if meta.get("has_audio"):
            parts.append("audio")
        assigned = self.media_bin.bin_map.get(path)
        if assigned:
            parts.append(f"bin: {assigned}")
        self.media_details.setText(" | ".join(parts))
        self.media_details.setToolTip(path)

    def _populate_media_bin(self, segments):
        paths = []
        for segment in segments:
            if segment.visual.file:
                paths.append(segment.visual.file)
            if segment.audio.file:
                paths.append(segment.audio.file)
        existing = [path for path in paths if os.path.exists(path)]
        self._media_total = len(existing)
        # Keep the initial workspace light. Load the first page of assets now;
        # a search or filter can request the rest later.
        self._media_queue = existing[:48]
        self._media_added = 0
        if hasattr(self, "lbl_media_count"):
            if self._media_total > len(self._media_queue):
                self.lbl_media_count.setText(
                    f"showing {len(self._media_queue)} of {self._media_total}")
            else:
                self.lbl_media_count.setText(
                    f"{self._media_total} asset"
                    f"{'s' if self._media_total != 1 else ''}")
        self._update_media_empty()
        QTimer.singleShot(0, self._pump_media_bin)

    def _pump_media_bin(self):
        queue = getattr(self, "_media_queue", None)
        if not queue:
            return
        for path in queue[:16]:
            self.media_bin.add_media(path)
            self._media_added += 1
        self._media_queue = queue[16:]
        self._update_media_empty()
        if self._media_queue:
            QTimer.singleShot(16, self._pump_media_bin)

    def refresh_from_project(self):
        """Reload the canonical sequence, not the legacy segment list."""
        store = (self.project.settings.get("sequences")
                 if self.project is not None else None)
        if isinstance(store, dict) and store:
            active = str(self.project.settings.get("active_sequence", ""))
            if active not in store:
                active = next(iter(store))
            data = store.get(active, {}).get("timeline")
            if isinstance(data, dict) and data.get("clips"):
                fingerprint = repr(data.get("clips"))
                if fingerprint == getattr(
                        self, "_canonical_fingerprint", None):
                    return
                if self._dirty:
                    return
                self.timeline = Timeline.from_dict(data)
                self._canonical_fingerprint = fingerprint
                self._segments_fingerprint = self._fingerprint(
                    self.project.segments)
                self.canvas.set_timeline(self.timeline)
                self._populate_media_bin(self.project.segments)
                self._refresh_inspector()
                return
        self.set_project_segments(self.project.segments)

    def set_project_segments(self, segments):
        fingerprint = self._fingerprint(segments)
        if fingerprint == self._segments_fingerprint:
            return
        from core.project import Project
        temp = Project(name="assemble", segments=list(segments))
        self.timeline = Timeline.from_project(temp)
        self._dirty = False
        self._segments_fingerprint = fingerprint
        self.canvas.set_timeline(self.timeline)
        self._populate_media_bin(segments)
        self._refresh_inspector()

    def move_track(self, source, direction):
        target = source + direction
        if source not in (0, 1) or target not in (0, 1):
            return
        before_clips = copy.deepcopy(self.timeline.clips)
        before_state = {
            "muted_tracks": set(self.timeline.muted_tracks),
            "hidden_tracks": set(self.timeline.hidden_tracks),
            "locked_tracks": set(self.timeline.locked_tracks),
            "track_heights": dict(self.timeline.track_heights),
        }
        for clip in self.timeline.clips:
            if clip.track == source:
                clip.track = target
            elif clip.track == target:
                clip.track = source

        def swap(values, first, second):
            first_on = first in values
            second_on = second in values
            values.discard(first)
            values.discard(second)
            if first_on:
                values.add(second)
            if second_on:
                values.add(first)

        for name in ("muted_tracks", "hidden_tracks", "locked_tracks"):
            swap(getattr(self.timeline, name), source, target)
        heights = self.timeline.track_heights
        heights[source], heights[target] = (
            heights.get(target, TRACK_H), heights.get(source, TRACK_H))
        after_clips = copy.deepcopy(self.timeline.clips)
        after_state = {
            "muted_tracks": set(self.timeline.muted_tracks),
            "hidden_tracks": set(self.timeline.hidden_tracks),
            "locked_tracks": set(self.timeline.locked_tracks),
            "track_heights": dict(self.timeline.track_heights),
        }
        self.undo_stack.do(ReplaceTimelineState(
            before_clips, after_clips, before_state, after_state,
            "Reorder track"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText("Track reordered")
        self._refresh_inspector()

    def add_marker(self):
        before_clips = copy.deepcopy(self.timeline.clips)
        before = copy.deepcopy(self.timeline.markers)
        colors = (PAINT["caption_hi"], PAINT["cyan"], PAINT["rose"], PAINT["amber"])
        time_value = round(max(0.0, self.canvas.playhead), 3)
        marker = {
            "time": time_value,
            "name": f"Marker {len(before) + 1}",
            "color": colors[len(before) % len(colors)],
        }
        self.timeline.markers.append(marker)
        self.timeline.markers.sort(key=lambda item: item["time"])
        after = copy.deepcopy(self.timeline.markers)
        self.undo_stack.do(ReplaceTimelineState(
            before_clips, copy.deepcopy(self.timeline.clips),
            {"markers": before}, {"markers": after}, "Add marker"),
            self.timeline)
        self._touch()
        self.canvas.update()
        self.lbl_status_msg.setText(f"Marker added at {time_value:.2f}s")
        self.canvas.setFocus()

    def delete_marker(self):
        if not self.timeline.markers:
            return
        target = min(
            self.timeline.markers,
            key=lambda item: abs(float(item.get("time", 0.0))
                                 - self.canvas.playhead))
        before_clips = copy.deepcopy(self.timeline.clips)
        before = copy.deepcopy(self.timeline.markers)
        self.timeline.markers = [
            item for item in self.timeline.markers if item is not target]
        after = copy.deepcopy(self.timeline.markers)
        self.undo_stack.do(ReplaceTimelineState(
            before_clips, copy.deepcopy(self.timeline.clips),
            {"markers": before}, {"markers": after}, "Delete marker"),
            self.timeline)
        self._touch()
        self.canvas.update()
        self.lbl_status_msg.setText("Marker deleted")

    def on_track_heights_changed(self):
        self.timeline.track_heights = {
            index: int(height)
            for index, height in enumerate(self.canvas.track_heights)}
        self._touch()
        self.lbl_status_msg.setText("Track height changed")

    def _on_canvas_action(self, action):
        if action.startswith("move_track:"):
            _, source, direction = action.split(":")
            self.move_track(int(source), int(direction))
            return
        if action.startswith("speed:"):
            self.set_clip_speed(float(action.split(":", 1)[1]))
            return
        if action.startswith("transition_style:"):
            self.apply_transition_preset(action.split(":", 1)[1])
            return
        if action.startswith("open_library:"):
            self.show_library(action.split(":", 1)[1])
            return
        actions = {
            "add_adjustment": self.add_adjustment_layer,
            "compound_create": self.create_compound_clip,
            "compound_expand": self.expand_compound_clip,
            "compound_open": self.open_nested_sequence,
            "zoom_fit": self.fit_timeline,
            "add_marker": self.add_marker,
            "delete_marker": self.delete_marker,
            "split": self.split_clip,
            "delete": self.delete_clip,
            "delete_selected": self.delete_selected,
            "ripple_delete": self.ripple_delete,
            "close_gap": self.close_gap_at_playhead,
            "copy": self.copy_clip,
            "duplicate": self.duplicate_clip,
            "paste": self.paste_clip,
            "effects": self.edit_effects,
            "transition": self.set_clip_transition,
        }
        callback = actions.get(action)
        if callback is not None:
            callback()

    def _refresh_inspector(self):
        if hasattr(self, "lbl_sequence_status"):
            fps = int(self.project.settings.get("fps", 30) or 30) \
                if self.project else 30
            self.lbl_sequence_status.setText(
                f"{len(self.timeline.clips)} clips | "
                f"{self._format(self.timeline.duration)} | {fps} fps")
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        for slider, label in getattr(self, "adjust_sliders", {}).values():
            slider.setEnabled(False)
        if hasattr(self, "adjust_container"):
            self.adjust_container.hide()
        if hasattr(self, "btn_color_balance"):
            self.btn_color_balance.hide()
        if hasattr(self, "btn_color_wheels"):
            self.btn_color_wheels.hide()
        if hasattr(self, "btn_track"):
            self.btn_track.hide()
        if hasattr(self, "btn_lut"):
            self.btn_lut.hide()
        if hasattr(self, "btn_lut_clear"):
            self.btn_lut_clear.hide()
        if hasattr(self, "audio_bus_row"):
            self.audio_bus_row.hide()
        if hasattr(self, "btn_open_nested"):
            self.btn_open_nested.hide()
        if hasattr(self, "transform_container"):
            self.transform_container.hide()
        if hasattr(self, "speed_container"):
            self.speed_container.hide()
        if hasattr(self, "angle_row"):
            self.angle_row.hide()
        if hasattr(self, "audio_volume_row"):
            self.audio_volume_row.hide()
        if hasattr(self, "duck_row"):
            self.duck_row.hide()
        if hasattr(self, "caption_row"):
            self.caption_row.hide()
        if hasattr(self, "btn_inspector_effects"):
            self.btn_inspector_effects.hide()
            self.btn_inspector_transition.hide()
        if clip is None:
            width = int(self.project.settings.get("width", 1080))
            height = int(self.project.settings.get("height", 1920))
            fps = int(self.project.settings.get("fps", 30) or 30)
            self.lbl_inspector_name.setText("Sequence 01")
            self.lbl_inspector_details.setText(
                f"{width} x {height} | {fps} fps\n"
                f"Duration {self._format(self.timeline.duration)} | "
                f"{len(self.timeline.clips)} clips\n\n"
                "Select a clip to edit effects, transitions and keyframes.")
            self.inspector_tabs.set_playhead(self.canvas.playhead)
            self.inspector_tabs.set_clip(None)
            return
        self.btn_inspector_effects.setVisible(clip.role == "video")
        self.btn_inspector_transition.setVisible(clip.role == "video")
        self.adjust_container.setVisible(
            clip.role in ("video", "adjustment"))
        self.btn_color_balance.setVisible(clip.role == "video")
        self.btn_color_wheels.setVisible(clip.role == "video")
        self.btn_lut.setVisible(clip.role == "video")
        self.btn_lut_clear.setVisible(
            clip.role == "video" and bool(clip.effects.get("lut_path")))
        self.btn_open_nested.setVisible(
            clip.media_type == "sequence" and bool(clip.sequence_id))
        self.transform_container.setVisible(clip.role == "video")
        self.speed_container.setVisible(clip.role == "video")
        self.angle_row.setVisible(clip.role == "video")
        self.btn_track.setVisible(
            clip.role == "video" and clip.track == 1)
        if clip.role == "video":
            self.angle_combo.blockSignals(True)
            self.angle_combo.clear()
            angles = list(clip.angles) or [clip.source_path]
            for path in angles:
                self.angle_combo.addItem(os.path.basename(path), path)
            index = max(0, min(len(angles) - 1, clip.angle_index))
            self.angle_combo.setCurrentIndex(index)
            self.angle_combo.blockSignals(False)
            self.btn_add_angles.setEnabled(
                clip.media_type in ("video", "clip"))
        if hasattr(self, "motion_tab_index"):
            self.inspector_tabs.setTabVisible(
                self.motion_tab_index, clip.role == "video")
            if clip.role != "video" and (
                    self.inspector_tabs.currentIndex()
                    == self.motion_tab_index):
                self.inspector_tabs.setCurrentIndex(
                    3 if clip.role == "audio" else 4)
        if clip.role == "video":
            self.speed_spin.blockSignals(True)
            self.speed_spin.setValue(clip.speed)
            self.speed_spin.blockSignals(False)
            self.blend_combo.blockSignals(True)
            self.blend_combo.setCurrentText(clip.blend_mode)
            self.blend_combo.blockSignals(False)
            values = {
                "Scale": clip.scale,
                "Position X": clip.position_x,
                "Position Y": clip.position_y,
                "Rotation": clip.rotation,
                "Opacity": clip.opacity,
            }
            for name, spin in self.transform_fields.items():
                spin.blockSignals(True)
                spin.setValue(values[name])
                spin.blockSignals(False)
        self.caption_row.setVisible(clip.role == "caption")
        if clip.role == "caption":
            self.caption_text.setText(clip.text)
        self.audio_volume_row.setVisible(clip.role == "audio")
        self.duck_row.setVisible(clip.role == "audio")
        self.audio_bus_row.setVisible(clip.role == "audio")
        if clip.role == "audio":
            self.audio_bus.blockSignals(True)
            bus_index = self.audio_bus.findData(
                getattr(clip, "audio_bus", "dialogue"))
            self.audio_bus.setCurrentIndex(max(0, bus_index))
            self.audio_bus.blockSignals(False)
            self.audio_volume.blockSignals(True)
            self.audio_volume.setValue(int(round(clip.volume * 100)))
            self.audio_volume.blockSignals(False)
            self.audio_volume_value.setText(str(self.audio_volume.value()))
            self.duck_check.blockSignals(True)
            self.duck_depth.blockSignals(True)
            self.duck_check.setChecked(clip.duck)
            self.duck_depth.setValue(clip.duck_level)
            self.duck_check.blockSignals(False)
            self.duck_depth.blockSignals(False)
        if clip.role in ("video", "adjustment"):
            values = {
                "brightness": int(round(
                    float(clip.effects.get("brightness", 0.0)) * 100)),
                "contrast": int(round(
                    float(clip.effects.get("contrast", 1.0)) * 100)),
                "saturation": int(round(
                    float(clip.effects.get("saturation", 1.0)) * 100)),
                "temperature": int(round(
                    float(clip.effects.get("temperature", 0.0)) * 100)),
                "gamma": int(round(
                    float(clip.effects.get("gamma", 1.0)) * 100)),
            }
            for name, (slider, label) in self.adjust_sliders.items():
                slider.blockSignals(True)
                slider.setValue(values[name])
                slider.blockSignals(False)
                label.setText(str(values[name]))
                slider.setEnabled(True)
        role = {"video": "Video", "caption": "Caption",
                "audio": "Audio",
                "adjustment": "Adjustment"}.get(
                    clip.role, clip.role.title())
        self.lbl_inspector_name.setText(clip.name or role)
        keys = (len(clip.volume_keyframes) + len(clip.opacity_keyframes)
                + len(clip.position_keyframes) + len(clip.scale_keyframes))
        self.lbl_inspector_details.setText(
            f"{role} | Track {clip.track}\n"
            f"Start {self._format(clip.start)} | Duration {clip.duration:.2f}s\n"
            f"Keyframes: {keys}")
        self.inspector_tabs.set_playhead(self.canvas.playhead)
        self.inspector_tabs.set_clip(clip)

    def on_inspector_edit(self, label, mutator):
        """Undoable inspector edit (M2 tabs) on the selected clip."""
        clip = self.timeline.find(self.selected_id) \
            if self.selected_id else None
        if clip is None:
            return
        before = copy.deepcopy(self.timeline.clips)
        mutator(clip)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, label), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()

    def on_compare_changed(self, before):
        """Before/after: bypass preview grade + show BEFORE badge."""
        self._compare_before = bool(before)
        if hasattr(self, "compare_badge"):
            self.compare_badge.setVisible(bool(before))
            self.compare_badge.raise_()
        self.refresh_preview()

    def on_selected(self, clip):
        self.selected_id = clip.id if clip else None
        self._inspector_was_visible = clip is not None
        for name in ("btn_inspector", "btn_inspector_compact"):
            button = getattr(self, name, None)
            if button is not None:
                button.blockSignals(True)
                button.setChecked(clip is not None)
                button.blockSignals(False)
        self._apply_responsive_layout()
        self._refresh_inspector()
        if hasattr(self, "keyframe_lane"):
            self.keyframe_lane.set_context(
                self.timeline, self.selected_id, self.canvas.playhead)

    def apply_bus_gain(self, key, value):
        if self.project is not None:
            self.project.settings[key] = value / 100.0
            self._touch()
        self.update_mixer_meters()

    def apply_bus_mute(self, key, checked):
        if self.project is not None:
            self.project.settings["bus_mute_" + key.replace("bus_", "")] = bool(checked)
            self._touch()
        self.update_mixer_meters()

    def apply_bus_solo(self, key, checked):
        if self.project is not None:
            self.project.settings["bus_solo_" + key.replace("bus_", "")] = bool(checked)
            self._touch()
        self.update_mixer_meters()

    def _compute_peak_async(self, path, bucket, seconds):
        """Background ffmpeg peak probe; fills _peak_cache for _peak_at."""
        level = 0.0
        try:
            ffmpeg = tool_path("ffmpeg")
            if ffmpeg:
                result = subprocess.run(
                    [ffmpeg, "-hide_banner", "-loglevel", "error",
                     "-ss", f"{seconds:.3f}", "-t", "0.4",
                     "-i", path, "-vn", "-ac", "1", "-ar", "8000",
                     "-f", "s16le", "-"],
                    capture_output=True, timeout=3)
                samples = array.array("h", result.stdout)
                level = max((abs(value) for value in samples),
                            default=0) / 32768.0
        except (OSError, subprocess.SubprocessError, ValueError):
            level = 0.0
        with self._peak_lock:
            self._peak_cache[(path, bucket)] = level
            self._peak_pending.discard((path, bucket))
            if len(self._peak_cache) > 800:
                for old_key in list(self._peak_cache)[:200]:
                    self._peak_cache.pop(old_key, None)

    def _peak_at(self, clip, seconds):
        path = clip.source_path or ""
        if not path or not os.path.exists(path):
            return 0.0
        if not path.lower().endswith(".wav"):
            # Never spawn ffmpeg on the UI thread for a meter tick: return
            # the cached peak (or the nearest earlier bucket) immediately
            # and compute missing buckets on a background thread. The
            # meter picks the value up on a later tick.
            bucket = int(max(0.0, seconds) * 4)
            key = (path, bucket)
            with self._peak_lock:
                if key in self._peak_cache:
                    return self._peak_cache[key]
                fallback = self._peak_cache.get((path, bucket - 1), 0.0)
                if key in self._peak_pending:
                    return fallback
                self._peak_pending.add(key)
            threading.Thread(
                target=self._compute_peak_async,
                args=(path, bucket, max(0.0, seconds)),
                daemon=True, name="peak-meter").start()
            return fallback
        bucket = int(max(0.0, seconds) * 10)
        key = (path, bucket)
        if key in self._peak_cache:
            return self._peak_cache[key]
        try:
            with wave.open(path, "rb") as handle:
                rate = handle.getframerate()
                width = handle.getsampwidth()
                channels = handle.getnchannels()
                handle.setpos(min(handle.getnframes(),
                                  int(max(0.0, seconds) * rate)))
                frames = handle.readframes(max(1, int(rate * 0.15)))
            if width == 2:
                samples = array.array("h", frames)
                peak = max((abs(value) for value in samples), default=0)
                level = peak / 32768.0
            elif width == 1:
                samples = array.array("B", frames)
                level = max((abs(value - 128) for value in samples),
                            default=0) / 128.0
            else:
                level = 0.0
            if channels > 1:
                level = min(1.0, level)
            self._peak_cache[key] = level
            if len(self._peak_cache) > 800:
                for old_key in list(self._peak_cache)[:200]:
                    self._peak_cache.pop(old_key, None)
            return level
        except (OSError, wave.Error, ValueError):
            return 0.0

    def update_mixer_meters(self):
        if not hasattr(self, "mixer_rows"):
            return
        if not self.is_playing:
            for _slider, meter, _mute, _solo in self.mixer_rows.values():
                meter.setValue(0)
            self._meter_values.clear()
            if hasattr(self, "master_meter"):
                self.master_meter.set_level(0.0)
            return
        active = [clip for clip in self.timeline.clips
                  if clip.role == "audio"
                  and clip.start <= self.canvas.playhead <= clip.end]
        solo_active = any(
            solo.isChecked()
            for _slider, _meter, _mute, solo in self.mixer_rows.values())
        for key, (slider, meter, mute, solo) in self.mixer_rows.items():
            bus = key.replace("bus_", "")
            if mute.isChecked() or (solo_active and not solo.isChecked()):
                meter.setValue(0)
                self._meter_values[bus] = 0.0
                continue
            peak = 0.0
            for clip in active:
                if getattr(clip, "audio_bus", "dialogue") != bus:
                    continue
                local = max(0.0, self.canvas.playhead - clip.start)
                source_time = clip.in_point + local * clip.speed
                peak = max(peak, self._peak_at(clip, source_time))
            gain = slider.value() / 100.0
            target = max(0.0, min(1.0, peak * gain))
            previous = self._meter_values.get(bus, 0.0) * 0.82
            value = max(target, previous)
            self._meter_values[bus] = value
            meter.setValue(int(value * 100))
        if hasattr(self, "master_meter"):
            self.master_meter.set_level(
                max(self._meter_values.values(), default=0.0))

    def scrub_to(self, value):
        if getattr(self, "_source_mode", False):
            self._source_seek(
                self._source_duration * value / 1000.0)
            return
        duration = float(self.timeline.duration or 0.0)
        if duration <= 0:
            return
        self._stop_playback()
        seconds = max(0.0, min(duration, duration * value / 1000.0))
        self.canvas.playhead = seconds
        self.on_playhead(seconds)
        self.canvas.update()

    def set_loop_enabled(self, enabled):
        self.loop_enabled = bool(enabled)
        self.btn_loop.setText("Loop on" if enabled else "Loop")

    def on_playhead(self, seconds):
        self.lbl_time.setText(self._format(seconds))
        if hasattr(self, "inspector_tabs"):
            self.inspector_tabs.set_playhead(seconds)
        duration = float(self.timeline.duration or 0.0)
        if duration > 0 and not self.scrub.isSliderDown():
            self.scrub.blockSignals(True)
            self.scrub.setValue(
                max(0, min(1000, int(seconds / duration * 1000))))
            self.scrub.blockSignals(False)
        nested = next(
            (clip for clip in self.timeline.clips
             if clip.track == 0 and clip.media_type == "sequence"
             and clip.start <= seconds < clip.end),
            None)
        self.lbl_nested.setVisible(nested is not None)
        if nested is not None:
            self.lbl_nested.setText(
                f"NESTED: {nested.name or nested.sequence_id}")
        self.update_mixer_meters()
        self.refresh_preview()

    def add_overlay_track(self):
        track = len(self.canvas.track_heights)
        self.canvas.track_heights.append(TRACK_H)
        self.timeline.track_heights[track] = TRACK_H
        self.canvas.setMinimumHeight(
            RULER_H + sum(self.canvas.track_heights)
            + TRACK_GAP * (len(self.canvas.track_heights) - 1) + 8)
        self.track_combo.addItem(f"Overlay {track - 2}", track)
        self.canvas.update()
        self._touch()
        self.lbl_status_msg.setText(
            f"Added overlay track {track - 1}")

    def adjust_track_zoom(self, delta):
        heights = [
            max(34, min(120, h + delta))
            for h in self.canvas.track_heights]
        self.canvas.track_heights = heights
        self.canvas.setMinimumHeight(
            RULER_H + sum(heights) + TRACK_GAP * 3 + 8)
        self.canvas.update()
        self.lbl_status_msg.setText(
            f"Track height: {heights[0]} px")

    def on_zoom(self, value):
        self.canvas.set_zoom(value)
        self.canvas._sync_thumbnail_labels()

    def sequence_tab_menu(self, position):
        index = self.sequence_tabs.tabAt(position)
        if index < 0:
            return
        menu = QMenu(self)
        menu.addAction(
            "Rename...", lambda: self.rename_sequence(index))
        menu.addAction(
            "Merge with previous", lambda: self.merge_sequence(index))
        menu.addAction(
            "Delete", lambda: self.delete_sequence(index))
        menu.exec(self.sequence_tabs.mapToGlobal(position))

    def _store_active_sequence(self):
        if not self.sequence_store:
            return
        name = self.timeline.name or "Sequence"
        self.sequence_store[self.active_sequence_id] = {
            "name": name, "timeline": self.timeline.to_dict(),
            "settings": {
                "width": int(self.project.settings.get("width", 1080)),
                "height": int(self.project.settings.get("height", 1920)),
                "fps": int(self.project.settings.get("fps", 30) or 30),
                "crossfade": float(
                    self.project.settings.get("crossfade", 0.0) or 0.0),
                "quality_preset": self.project.settings.get(
                    "quality_preset", "Standard (1080p)"),
                "encoder": self.project.settings.get("encoder", "libx264"),
                "export_presets": dict(
                    self.project.settings.get("export_presets", {})),
            }}
        if self.project is not None:
            self.project.settings["sequences"] = self.sequence_store
            self.project.settings["active_sequence"] = self.active_sequence_id

    def _apply_sequence_output(self, settings):
        if not settings:
            return
        self.project.settings["width"] = int(settings.get("width", 1080))
        self.project.settings["height"] = int(settings.get("height", 1920))
        self.project.settings["resolution"] = (
            f"{self.project.settings['width']}x"
            f"{self.project.settings['height']}")
        self.project.settings["fps"] = int(settings.get("fps", 30) or 30)
        self.project.settings["crossfade"] = float(
            settings.get("crossfade", 0.0) or 0.0)
        self.project.settings["quality_preset"] = settings.get(
            "quality_preset", "Standard (1080p)")
        self.project.settings["encoder"] = settings.get(
            "encoder", "libx264")
        self.project.settings["export_presets"] = dict(
            settings.get("export_presets", {}))
        width = self.project.settings["width"]
        height = self.project.settings["height"]
        fps = self.project.settings["fps"]
        self.canvas.default_transition = self.project.settings["crossfade"]
        if hasattr(self, "lbl_format"):
            self.lbl_format.setText(f"{width} x {height} | {fps} fps")
            self.lbl_aspect.setText(
                "9:16" if height > width
                else ("16:9" if width > height else "1:1"))

    def sequence_map(self):
        self._store_active_sequence()
        return {
            key: value.get("timeline", {})
            for key, value in self.sequence_store.items()
        }

    def _refresh_sequence_tabs(self):
        if not hasattr(self, "sequence_tabs"):
            return
        self.sequence_tabs.blockSignals(True)
        while self.sequence_tabs.count():
            self.sequence_tabs.removeTab(0)
        for sequence_id, data in self.sequence_store.items():
            self.sequence_tabs.addTab(data.get("name", sequence_id))
            if sequence_id == self.active_sequence_id:
                self.sequence_tabs.setCurrentIndex(
                    self.sequence_tabs.count() - 1)
        self.sequence_tabs.blockSignals(False)

    def _initialize_sequences(self, project):
        store = project.settings.get("sequences")
        if isinstance(store, dict) and store:
            self.sequence_store = store
        else:
            self.sequence_store = {
                "seq1": {"name": "Sequence 01",
                         "timeline": self.timeline.to_dict()}}
        self._sequence_counter = len(self.sequence_store) + 1
        active = str(project.settings.get("active_sequence", ""))
        if active not in self.sequence_store:
            active = next(iter(self.sequence_store))
        self.active_sequence_id = active
        defaults = {
            "width": int(project.settings.get("width", 1080)),
            "height": int(project.settings.get("height", 1920)),
            "fps": int(project.settings.get("fps", 30) or 30),
            "crossfade": float(project.settings.get("crossfade", 0.0) or 0.0),
            "quality_preset": project.settings.get(
                "quality_preset", "Standard (1080p)"),
            "encoder": project.settings.get("encoder", "libx264"),
            "export_presets": dict(
                project.settings.get("export_presets", {})),
        }
        try:
            from core.editor.presets import load_library
            shared = load_library(fallback=self._preset_fallback_path())
        except Exception:
            shared = {}
        defaults["export_presets"] = {
            **shared, **defaults["export_presets"]}
        for data in self.sequence_store.values():
            data.setdefault("settings", dict(defaults))
            data["settings"]["export_presets"] = {
                **shared,
                **dict(data["settings"].get("export_presets", {})),
            }
        data = self.sequence_store[active].get("timeline")
        if isinstance(data, dict):
            self.timeline = Timeline.from_dict(data)
            self.timeline.name = self.sequence_store[active].get(
                "name", self.timeline.name)
            self._bind_project_segments(self.timeline)
            project.segments = self.timeline.to_segments()
        self._apply_sequence_output(
            self.sequence_store[active].get("settings"))
        self._refresh_sequence_tabs()

    def _load_sequence(self, sequence_id):
        self.active_sequence_id = sequence_id
        self._preview_timeline_cache = None
        data = self.sequence_store[sequence_id].get("timeline", {})
        self.timeline = Timeline.from_dict(data)
        self.timeline.name = self.sequence_store[sequence_id].get(
            "name", self.timeline.name)
        self.undo_stack = UndoStack()
        self.selected_id = None
        self.canvas.selected_id = None
        self.canvas.selected_ids = set()
        self.canvas.playhead = 0.0
        self.canvas.set_timeline(self.timeline)
        self.refresh_nested_thumbnails()
        self.project.segments = self.timeline.to_segments()
        self.project.settings["active_sequence"] = sequence_id
        self._apply_sequence_output(
            self.sequence_store[sequence_id].get("settings"))
        self._segments_fingerprint = self._fingerprint(self.project.segments)
        self._refresh_inspector()
        self.refresh_caption_list()
        self.refresh_preview()
        self._refresh_sequence_tabs()
        self.lbl_status_msg.setText(
            f"{self.sequence_store[sequence_id]['name']}")

    def switch_sequence(self, index):
        if getattr(self, "_switching_sequence", False):
            return
        ids = list(self.sequence_store)
        if index < 0 or index >= len(ids):
            return
        sequence_id = ids[index]
        if sequence_id == self.active_sequence_id:
            return
        self._store_active_sequence()
        self._switching_sequence = True
        try:
            self._load_sequence(sequence_id)
        finally:
            self._switching_sequence = False

    def split_into_sequences(self, chunk_seconds=300.0):
        duration = float(self.timeline.duration)
        if duration <= chunk_seconds:
            QMessageBox.information(
                self, "Split sequences",
                "This timeline is shorter than five minutes.")
            return
        answer = QMessageBox.question(
            self, "Split sequences",
            f"Create {int(duration // chunk_seconds) + 1} five-minute "
            "sequence copies? The current sequence stays intact.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer != QMessageBox.Yes:
            return
        self._store_active_sequence()
        source = copy.deepcopy(self.timeline)
        start = 0.0
        part = 1
        while start < duration:
            end = min(duration, start + chunk_seconds)
            part_timeline = Timeline(name=f"Part {part}")
            for clip in source.clips:
                clip_start = max(start, clip.start)
                clip_end = min(end, clip.end)
                if clip_end <= clip_start:
                    continue
                item = TimelineClip.from_dict(clip.to_dict())
                offset = clip_start - clip.start
                item.start = clip_start - start
                item.duration = clip_end - clip_start
                if item.media_type != "image":
                    item.in_point = clip.in_point + offset
                part_timeline.add(item)
            while f"seq{self._sequence_counter}" in self.sequence_store:
                self._sequence_counter += 1
            sequence_id = f"seq{self._sequence_counter}"
            self.sequence_store[sequence_id] = {
                "name": f"Part {part}",
                "timeline": part_timeline.to_dict(),
                "settings": copy.deepcopy(
                    self.sequence_store[self.active_sequence_id].get(
                        "settings", {})),
            }
            self._sequence_counter += 1
            start = end
            part += 1
        self._refresh_sequence_tabs()
        self._touch()
        self.lbl_status_msg.setText(f"Created {part - 1} sequence parts")

    def add_sequence(self):
        self._store_active_sequence()
        while (f"seq{self._sequence_counter}"
               in self.sequence_store):
            self._sequence_counter += 1
        sequence_id = f"seq{self._sequence_counter}"
        name = f"Sequence {self._sequence_counter:02d}"
        self._sequence_counter += 1
        timeline = Timeline(name=name)
        self.sequence_store[sequence_id] = {
            "name": name, "timeline": timeline.to_dict(),
            "settings": {
                "width": int(self.project.settings.get("width", 1080)),
                "height": int(self.project.settings.get("height", 1920)),
                "fps": int(self.project.settings.get("fps", 30) or 30),
                "crossfade": float(
                    self.project.settings.get("crossfade", 0.0) or 0.0),
                "quality_preset": self.project.settings.get(
                    "quality_preset", "Standard (1080p)"),
                "encoder": self.project.settings.get("encoder", "libx264"),
                "export_presets": dict(
                    self.project.settings.get("export_presets", {})),
            }}
        self._refresh_sequence_tabs()
        self._load_sequence(sequence_id)

    def rename_sequence(self, index):
        ids = list(self.sequence_store)
        if index < 0 or index >= len(ids):
            return
        sequence_id = ids[index]
        name, ok = QInputDialog.getText(
            self, "Rename sequence", "Sequence name:",
            text=self.sequence_store[sequence_id].get("name", "Sequence"))
        if not ok or not name.strip():
            return
        self.sequence_store[sequence_id]["name"] = name.strip()
        if sequence_id == self.active_sequence_id:
            self.timeline.name = name.strip()
        self._refresh_sequence_tabs()

    def merge_sequence(self, index):
        ids = list(self.sequence_store)
        if index <= 0 or index >= len(ids):
            return
        self._store_active_sequence()
        previous_id, current_id = ids[index - 1], ids[index]
        previous = Timeline.from_dict(
            self.sequence_store[previous_id].get("timeline", {}))
        current = Timeline.from_dict(
            self.sequence_store[current_id].get("timeline", {}))
        offset = float(previous.duration)
        for clip in current.clips:
            item = TimelineClip.from_dict(clip.to_dict())
            item.start += offset
            previous.add(item)
        previous.name = (self.sequence_store[previous_id].get("name", "Part")
                         + " + "
                         + self.sequence_store[current_id].get("name", "Part"))
        self.sequence_store[previous_id]["name"] = previous.name
        self.sequence_store[previous_id]["timeline"] = previous.to_dict()
        del self.sequence_store[current_id]
        self._refresh_sequence_tabs()
        self._load_sequence(previous_id)
        self._touch()
        self.lbl_status_msg.setText(f"Merged into {previous.name}")

    def delete_sequence(self, index):
        ids = list(self.sequence_store)
        if len(ids) <= 1 or index < 0 or index >= len(ids):
            QMessageBox.information(
                self, "Sequences", "Keep at least one sequence.")
            return
        sequence_id = ids[index]
        answer = QMessageBox.question(
            self, "Delete sequence",
            f"Delete {self.sequence_store[sequence_id]['name']}?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        was_active = sequence_id == self.active_sequence_id
        del self.sequence_store[sequence_id]
        if was_active:
            self._load_sequence(next(iter(self.sequence_store)))
        else:
            self._refresh_sequence_tabs()

    def _first_visual_source(self, sequence_id, depth=0):
        if depth > 4:
            return ""
        data = self.sequence_store.get(sequence_id, {})
        timeline = Timeline.from_dict(data.get("timeline", {}))
        for clip in timeline.clips:
            if clip.media_type == "sequence" and clip.sequence_id:
                nested = self._first_visual_source(
                    clip.sequence_id, depth + 1)
                if nested:
                    return nested
            if (clip.role == "video" and clip.source_path
                    and clip.media_type in ("image", "video")
                    and os.path.exists(clip.source_path)):
                return clip.source_path
        return ""

    def refresh_nested_thumbnails(self):
        changed = False
        for clip in self.timeline.clips:
            if clip.media_type != "sequence" or not clip.sequence_id:
                continue
            source = self._first_visual_source(clip.sequence_id)
            if source and source != clip.source_path:
                clip.source_path = source
                changed = True
        if changed:
            self.canvas.update()

    def insert_nested_sequence(self):
        choices = [
            data.get("name", sequence_id)
            for sequence_id, data in self.sequence_store.items()
            if sequence_id != self.active_sequence_id]
        if not choices:
            QMessageBox.information(
                self, "Nested sequence", "Create a second sequence first.")
            return
        name, ok = QInputDialog.getItem(
            self, "Nested sequence", "Insert sequence:",
            choices, 0, False)
        if not ok:
            return
        sequence_id = next(
            key for key, data in self.sequence_store.items()
            if data.get("name", key) == name)
        child = Timeline.from_dict(
            self.sequence_store[sequence_id].get("timeline", {}))
        if not child.clips:
            QMessageBox.information(
                self, "Nested sequence", "That sequence is empty.")
            return
        clip = TimelineClip(
            source_path=self._first_visual_source(sequence_id),
            start=self.canvas.playhead,
            duration=max(0.2, child.duration), track=0,
            name=name, media_type="sequence", role="video",
            sequence_id=sequence_id)
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.lbl_status_msg.setText(f"Nested sequence: {name}")

    def open_preset_library(self):
        if self.project is None:
            return
        before_settings = copy.deepcopy(self.project.settings)
        sync_dir = self.project.settings.get("preset_sync_dir", "")
        try:
            from core.editor.presets import load_library, sync_path
            shared = load_library(
                fallback=self._preset_fallback_path(),
                extra=sync_path(sync_dir) if sync_dir else None)
        except Exception:
            shared = {}
        dialog = ExportPresetLibraryDialog(
            {**shared, **self.project.settings.get("export_presets", {})},
            self,
            sync_dir=self.project.settings.get("preset_sync_dir", ""))
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        self.project.settings["preset_sync_dir"] = dialog.sync_dir
        try:
            from core.editor.presets import merge_into_library, sync_path
            extra = sync_path(dialog.sync_dir) if dialog.sync_dir else None
            merged, saved = merge_into_library(
                values, dialog.deleted_values(),
                fallback=self._preset_fallback_path(), extra=extra)
        except Exception:
            merged, saved = values, False
        self.project.settings["export_presets"] = merged
        self._store_active_sequence()
        self.record_settings_history(
            "Export presets", before_settings)
        self._start_preset_sync_watch()
        self.lbl_status_msg.setText(
            f"{len(merged)} export preset(s)"
            + ("" if saved else " (global save unavailable)"))

    def open_sequence_settings(self):
        if self.project is None or not self.sequence_store:
            return
        before_settings = copy.deepcopy(self.project.settings)
        current = self.sequence_store[self.active_sequence_id]
        dialog = SequenceSettingsDialog(
            current.get("name", "Sequence"),
            current.get("settings", self.project.settings), self)
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        self.timeline.name = values["name"]
        current["name"] = values["name"]
        current["settings"] = {
            "width": values["width"], "height": values["height"],
            "fps": values["fps"], "crossfade": values["crossfade"],
            "quality_preset": values["quality_preset"],
            "encoder": values["encoder"],
        }
        self._apply_sequence_output(current["settings"])
        self._store_active_sequence()
        self.record_settings_history(
            "Sequence settings", before_settings)
        self._refresh_sequence_tabs()
        self._touch()
        self.canvas.update()
        self.project.settings["sequences"] = self.sequence_store
        self.lbl_status_msg.setText("Sequence settings updated")

    def open_nested_sequence(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if (clip is None or clip.media_type != "sequence"
                or clip.sequence_id not in self.sequence_store):
            QMessageBox.information(
                self, "Nested sequence", "Select a nested sequence clip first.")
            return
        index = list(self.sequence_store).index(clip.sequence_id)
        self.switch_sequence(index)
        self.lbl_status_msg.setText(
            f"Editing nested: {self.sequence_store[clip.sequence_id]['name']}")

    def set_snap(self, enabled):
        self.canvas.snap_enabled = bool(enabled)
        self.canvas.update()

    def _toggle_snap_from_menu(self):
        enabled = not bool(getattr(self.canvas, "snap_enabled", True))
        self.btn_snap.setChecked(enabled)
        self.set_snap(enabled)

    def _toggle_inspector_from_menu(self):
        checked = not self.btn_inspector.isChecked()
        self.btn_inspector.setChecked(checked)
        self.toggle_inspector(checked)

    def _viewport_width(self):
        scroll = getattr(self, "timeline_scroll", None)
        if scroll is not None and scroll.viewport().width() > 50:
            return scroll.viewport().width()
        return max(400, self.canvas.width())

    def fit_timeline(self):
        """Fit the WHOLE sequence in the viewport (Premiere \\ key)."""
        duration = max(0.5, float(self.timeline.duration))
        available = max(200.0, self._viewport_width() - LEFT_GUTTER - 24)
        value = int((available / (duration * PPS)) * 100)
        self.zoom.setValue(max(5, min(800, value)))
        scroll = getattr(self, "timeline_scroll", None)
        if scroll is not None:
            scroll.horizontalScrollBar().setValue(0)
        self.lbl_status_msg.setText(f"Fit {duration:.1f}s sequence")

    def zoom_to_selection(self):
        clips = [c for c in self.timeline.clips
                 if c.id in self.canvas.selected_ids]
        if not clips:
            self.fit_timeline()
            return
        start = min(c.start for c in clips)
        span = max(0.2, max(c.end for c in clips) - start)
        available = max(200.0, self._viewport_width() - LEFT_GUTTER - 24)
        self.zoom.setValue(max(5, min(800, int(available / (span * PPS) * 100))))
        self._scroll_to_time(start, align="left")

    # ------------------------------------------------ M3 shell actions
    def show_library(self, kind):
        """Open a library workspace tab by kind (Tools menu)."""
        labels = {"transition": "Transitions", "title": "Titles",
                  "caption": "Captions", "effect": "Effects",
                  "audio": "Audio", "media": "Media"}
        label = labels.get(kind, kind)
        if hasattr(self, "workspace_tabs"):
            self.workspace_tabs.setCurrentIndex(0)
        if hasattr(self, "left_tabs"):
            self.left_tabs.show()
            for index in range(self.left_tabs.count()):
                if self.left_tabs.tabText(index) == label:
                    self.left_tabs.setCurrentIndex(index)
                    break
        self.lbl_status_msg.setText(f"{label} library")

    def show_inspector_tab(self, name):
        """Open an inspector tab by name (Tools > Color / Speed)."""
        if hasattr(self, "btn_inspector"):
            self.btn_inspector.setChecked(True)
            self.toggle_inspector(True)
        for index in range(self.inspector_tabs.count()):
            if self.inspector_tabs.tabText(index) == name:
                self.inspector_tabs.setCurrentIndex(index)
                break
        self.lbl_status_msg.setText(f"Inspector: {name}")

    def add_adjustment_layer(self, start=None, duration=None):
        """Adjustment layer over the selected clip or at the playhead."""
        from core.editor.shell import make_adjustment_clip
        clip = (self.timeline.find(self.selected_id)
                if self.selected_id else None)
        if start is None:
            start = clip.start if clip is not None else self.canvas.playhead
        if duration is None:
            duration = clip.duration if clip is not None else 5.0
        layer = make_adjustment_clip(start, duration, track=1)
        # Find a free overlay track for this range.
        track = 1
        while self.timeline.overlap_for(layer, start, track) is not None:
            track += 1
            if track in (2, 3):
                track += 1
            if track > 8:
                self.lbl_status_msg.setText(
                    "No free overlay track for an adjustment layer")
                return None
        layer.track = track
        if track >= len(self.canvas.track_heights):
            self.add_overlay_track()
        self.undo_stack.do(AddClip(layer), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = layer.id
        self.canvas.selected_id = layer.id
        self.canvas.selected_ids = {layer.id}
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            "Adjustment layer added - grade it in Inspector > Color")
        return layer

    def create_compound_clip(self):
        """Group selected clips into one compound (nested sequence) clip."""
        from core.editor.shell import make_compound
        ids = set(getattr(self.canvas, "selected_ids", set()) or set())
        if self.selected_id:
            ids.add(self.selected_id)
        clips = [c for c in self.timeline.clips if c.id in ids]
        if not clips:
            self.lbl_status_msg.setText(
                "Select clips first, then Create Compound Clip")
            return None
        if not any(c.role in ("video", "adjustment") for c in clips):
            self.lbl_status_msg.setText(
                "A compound clip needs at least one picture clip")
            return None
        while f"seq{self._sequence_counter}" in self.sequence_store:
            self._sequence_counter += 1
        sequence_id = f"seq{self._sequence_counter}"
        self._sequence_counter += 1
        name = f"Compound {sequence_id[3:]}"
        child_data, compound = make_compound(clips, name, sequence_id)
        self.sequence_store[sequence_id] = {
            "name": name, "timeline": child_data,
            "settings": dict(
                self.sequence_store.get(
                    self.active_sequence_id, {}).get("settings", {}))}
        before = copy.deepcopy(self.timeline.clips)
        remaining = [c for c in self.timeline.clips if c.id not in ids]
        self.timeline.clips = remaining + [compound]
        self.timeline._sort()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Create compound clip"),
            self.timeline)
        self._store_active_sequence()
        self._refresh_sequence_tabs()
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = compound.id
        self.canvas.selected_id = compound.id
        self.canvas.selected_ids = {compound.id}
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"{name}: {len(clips)} clips grouped. "
            "Right-click > Expand Compound Clip to undo the grouping.")
        return compound

    def expand_compound_clip(self):
        from core.editor.shell import expand_compound
        clip = (self.timeline.find(self.selected_id)
                if self.selected_id else None)
        if (clip is None or clip.media_type != "sequence"
                or clip.sequence_id not in self.sequence_store):
            self.lbl_status_msg.setText(
                "Select a compound clip first")
            return None
        child_data = self.sequence_store[clip.sequence_id].get(
            "timeline", {})
        expanded = expand_compound(clip, child_data)
        before = copy.deepcopy(self.timeline.clips)
        self.timeline.clips = [
            c for c in self.timeline.clips if c.id != clip.id] + expanded
        self.timeline._sort()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Expand compound clip"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        ids = {c.id for c in expanded}
        self.canvas.selected_ids = ids
        self.selected_id = next(iter(ids), None)
        self.canvas.selected_id = self.selected_id
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Expanded into {len(expanded)} clips")
        return expanded

    def set_clip_speed(self, speed):
        clip = (self.timeline.find(self.selected_id)
                if self.selected_id else None)
        if clip is None or clip.role not in ("video", "audio"):
            self.lbl_status_msg.setText("Select a clip to change speed")
            return
        if hasattr(self, "speed_spin"):
            self.speed_spin.setValue(float(speed))
        if clip.role == "video":
            self.apply_speed()
        else:
            before = copy.deepcopy(self.timeline.clips)
            source_duration = clip.duration * clip.speed
            clip.speed = max(0.25, min(4.0, float(speed)))
            clip.duration = max(0.1, source_duration / clip.speed)
            after = copy.deepcopy(self.timeline.clips)
            self.undo_stack.do(
                ReplaceTimeline(before, after, "Change clip speed"),
                self.timeline)
            self._touch()
            self.canvas.set_timeline(self.timeline)

    def _zoom_to_cursor(self, factor, cursor_x):
        """Zoom keeping the time under the cursor fixed on screen."""
        scroll = getattr(self, "timeline_scroll", None)
        bar = scroll.horizontalScrollBar() if scroll is not None else None
        anchor_time = self.canvas.time_at_x(cursor_x)
        viewport_x = cursor_x - (bar.value() if bar else 0)
        self.zoom.setValue(max(5, min(800, int(self.zoom.value() * factor))))
        if bar is not None:
            bar.setValue(max(0, int(self.canvas.x_at_time(anchor_time)
                                    - viewport_x)))
        self.canvas._sync_thumbnail_labels()

    def _scroll_to_time(self, seconds, align="left"):
        scroll = getattr(self, "timeline_scroll", None)
        if scroll is None:
            return
        bar = scroll.horizontalScrollBar()
        x = self.canvas.x_at_time(seconds)
        if align == "left":
            bar.setValue(max(0, int(x - LEFT_GUTTER - 12)))
        else:
            bar.setValue(max(0, int(x - self._viewport_width() * 0.15)))

    def follow_playhead(self):
        """Page the timeline so the playhead stays visible in playback."""
        scroll = getattr(self, "timeline_scroll", None)
        if scroll is None:
            return
        bar = scroll.horizontalScrollBar()
        x = self.canvas.x_at_time(self.canvas.playhead)
        left, right = bar.value(), bar.value() + self._viewport_width()
        if x < left + LEFT_GUTTER or x > right - 40:
            bar.setValue(max(0, int(x - LEFT_GUTTER - 24)))

    def set_in_out(self, which):
        self.canvas.set_in_out(which)
        if which == "clear":
            self.lbl_status_msg.setText("In/out range cleared")
        else:
            self.lbl_status_msg.setText(
                f"{which.capitalize()} point {self._format(self.canvas.playhead)}")

    def ripple_trim_to_playhead(self, edge):
        clip = (self.timeline.find(self.selected_id)
                if self.selected_id is not None else None)
        if clip is None or not (clip.start < self.canvas.playhead < clip.end):
            self.lbl_status_msg.setText(
                "Select a clip and place the playhead inside it")
            return
        before = copy.deepcopy(self.timeline.clips)
        if edge == "head":
            self.timeline.ripple_trim(clip.id, start=self.canvas.playhead)
        else:
            self.timeline.ripple_trim(clip.id, end=self.canvas.playhead)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(
            before, after, f"Ripple trim {edge}"), self.timeline)
        self._touch(); self.canvas.set_timeline(self.timeline)
        self.refresh_preview()

    def close_gap_at_playhead(self):
        before = copy.deepcopy(self.timeline.clips)
        width = self.timeline.close_gap(self.canvas.playhead)
        if width <= 0:
            self.lbl_status_msg.setText("No gap at the playhead")
            return
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(
            before, after, "Close gap"), self.timeline)
        self._touch(); self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(f"Closed {width:.2f}s gap")

    def apply_workspace(self, index):
        if getattr(self, "_focus_mode", False):
            self.btn_focus.setChecked(False)
        name = self.workspace_tabs.tabText(index)
        self._workspace = name
        if self.project is not None:
            self.project.settings["assemble_workspace"] = name
        if hasattr(self, "left_tabs"):
            self.left_tabs.setVisible(name == "Edit")
        if name == "Color":
            self.library_panel.hide()
            self.inspector_panel.show()
            self.timeline_frame.show()
            self.upper_splitter.setSizes([0, 1200, 320])
            self.btn_scopes.setChecked(True)
            self.inspector_tabs.setCurrentIndex(0)
        elif name == "Audio":
            self.library_panel.hide()
            self.inspector_panel.show()
            self.timeline_frame.show()
            self.upper_splitter.setSizes([0, 760, 320])
            self.inspector_tabs.setCurrentIndex(3)
        elif name == "Delivery":
            self.library_panel.hide()
            self.inspector_panel.show()
            self.timeline_frame.show()
            self.upper_splitter.setSizes([0, 900, 320])
            self.inspector_tabs.setCurrentIndex(5)
        else:
            self.library_panel.show()
            self.inspector_panel.show()
            self.timeline_frame.show()
            self.upper_splitter.setSizes([508, 700, 320])
        self.lbl_status_msg.setText(f"{name} workspace")

    def toggle_focus_monitor(self, checked):
        self._focus_mode = bool(checked)
        if checked:
            self.library_panel.hide()
            if hasattr(self, "left_tabs"):
                self.left_tabs.hide()
            self.inspector_panel.hide()
            self.timeline_frame.hide()
            self.upper_splitter.setSizes([0, 1400, 0])
            self.btn_focus.setText("Exit Focus")
        else:
            self.library_panel.show()
            if hasattr(self, "left_tabs"):
                self.left_tabs.setVisible(
                    getattr(self, "_workspace", "Edit") == "Edit")
            self.inspector_panel.show()
            self.timeline_frame.show()
            self.upper_splitter.setSizes([508, 700, 320])
            self.btn_focus.setText("Focus")

    def _toggle_empty_tracks(self):
        self.canvas.hide_empty_tracks = not self.canvas.hide_empty_tracks
        self.canvas.set_timeline(self.timeline)
        self._fit_timeline_frame()
        self.lbl_status_msg.setText(
            "Empty tracks " + ("hidden" if self.canvas.hide_empty_tracks
                               else "shown"))

    def _fit_timeline_frame(self):
        if not hasattr(self, "timeline_frame"):
            return
        visible = sum(height for height in self.canvas.track_heights
                      if height > 0)
        self.timeline_frame.setMaximumHeight(
            max(230, min(430, 150 + visible)))

    def _format(self, seconds):
        fps = max(1, int(self.project.settings.get("fps", 30) or 30)
                  if self.project else 30)
        total_frames = max(0, int(round(float(seconds) * fps)))
        frames = total_frames % fps
        total_seconds = total_frames // fps
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        secs = total_seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:02d}:{frames:02d}"

    def on_track_state(self):
        self._touch()
        self.canvas._sync_thumbnail_labels()
        self._refresh_inspector()
        self.refresh_preview()

    def _seek_to(self, seconds):
        self.canvas.playhead = max(0.0, float(seconds))
        self.on_playhead(self.canvas.playhead)
        self.canvas.update()
        self.refresh_preview()

    def apply_edit_op(self, kind, delta):
        """Roll/slip/slide the selected clip (undoable, clamped).

        kind: "roll" | "roll_head" | "slip" | "slide". The status
        line reports the delta actually applied, including refusal.
        """
        from core.editor.edit_ops import roll_edit, slide_edit, slip_edit
        clip = self.timeline.find(self.selected_id) \
            if self.selected_id else None
        if clip is None:
            self.lbl_status_msg.setText("Select a clip first")
            return 0.0
        before = copy.deepcopy(self.timeline.clips)
        if kind == "roll":
            applied = roll_edit(self.timeline, clip.id, delta)
            label = "Roll edit"
        elif kind == "roll_head":
            applied = roll_edit(
                self.timeline, clip.id, delta, edge="head")
            label = "Roll edit (head)"
        elif kind == "slip":
            source_total = None
            if clip.source_path and os.path.exists(clip.source_path):
                try:
                    source_total = float(
                        probe(clip.source_path).get("duration") or 0) or None
                except Exception:
                    source_total = None
            applied = slip_edit(
                self.timeline, clip.id, delta, source_total=source_total)
            label = "Slip edit"
        else:
            applied = slide_edit(self.timeline, clip.id, delta)
            label = "Slide edit"
        if not applied:
            self.lbl_status_msg.setText(
                f"{label}: no room (needs adjacent clip / source headroom)")
            return 0.0
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, label), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(f"{label}: {applied:+.2f}s")
        return applied

    def goto_adjacent_keyframe(self, direction):
        """Jump playhead to prev/next keyframe of the selected clip."""
        from core.editor.keyframe_lane import adjacent_keyframe_time
        clip = self.timeline.find(self.selected_id) \
            if self.selected_id else None
        if clip is None:
            return
        local = self.canvas.playhead - clip.start
        target = adjacent_keyframe_time(clip, local, direction)
        if target is None:
            self.lbl_status_msg.setText("No more keyframes that way")
            return
        self._seek_to(clip.start + target)

    def on_canvas_edit(self, before, after, label):
        self.undo_stack.do(ReplaceTimeline(before, after, label), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(label)
        self._refresh_inspector()

    def add_clip(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Add media", "", "Media (*.mp4 *.mov *.mkv *.webm *.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        self.media_bin.add_media(path)
        ext = os.path.splitext(path)[1].lower()
        is_image = ext in (".png", ".jpg", ".jpeg", ".webp")
        duration = 5.0
        if not is_image:
            try:
                duration = float(probe(path).get("duration", 0.0) or 3.0)
            except Exception:
                duration = 3.0
        clip = TimelineClip(
            source_path=path,
            start=self.timeline.duration,
            duration=max(0.2, min(duration, 60.0)),
            name=os.path.basename(path),
            media_type="image" if is_image else "video",
            track=int(self.track_combo.currentData() or 0),
        )
        if self.timeline.overlap_for(clip) is not None:
            QMessageBox.information(
                self, "Overlap", "That track already has a clip at this position.")
            return
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.selected_ids = {clip.id}
        self._load_timeline_thumbnails()
        self.refresh_preview()

    def _start_preset_sync_watch(self):
        sync_dir = self.project.settings.get("preset_sync_dir", "")
        watched = (self._preset_watcher.files()
                   + self._preset_watcher.directories())
        if watched:
            self._preset_watcher.removePaths(watched)
        if not sync_dir:
            self._preset_sync_timer.stop()
            return
        from core.editor.presets import sync_path
        self._preset_sync_mtime = None
        if os.path.isdir(sync_dir):
            self._preset_watcher.addPath(sync_dir)
        path = sync_path(sync_dir)
        if os.path.exists(path):
            self._preset_watcher.addPath(path)
        self._preset_sync_timer.start(15000)

    def _on_preset_file_changed(self, path):
        self._poll_preset_sync()
        from core.editor.presets import sync_path
        sync_dir = self.project.settings.get("preset_sync_dir", "")
        if sync_dir:
            target = sync_path(sync_dir)
            if os.path.exists(target) and target not in self._preset_watcher.files():
                self._preset_watcher.addPath(target)

    def _poll_preset_sync(self):
        sync_dir = self.project.settings.get("preset_sync_dir", "")
        if not sync_dir:
            self._preset_sync_timer.stop()
            return
        from core.editor.presets import load_library, merge_presets, sync_path
        path = sync_path(sync_dir)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return
        if mtime == self._preset_sync_mtime:
            return
        self._preset_sync_mtime = mtime
        shared = load_library(extra=path)
        if not shared:
            return
        before = copy.deepcopy(self.project.settings)
        current = dict(self.project.settings.get("export_presets", {}))
        merged, conflicts = merge_presets(current, shared)
        modes = {}
        if conflicts:
            dialog = PresetConflictDialog(
                conflicts, current, shared, self)
            if dialog.exec() == QDialog.Accepted:
                merged = dialog.merged()
                modes = dict(dialog.modes)
        if conflicts and self.project_path:
            try:
                from core.editor.presets import append_conflict
                for name, local_name in conflicts:
                    append_conflict(
                        self.project_path, name,
                        modes.get(name, "both"), local_name)
            except OSError:
                pass
        if merged == current:
            return
        self.project.settings["export_presets"] = merged
        self._store_active_sequence()
        self.record_settings_history("Synced presets", before)
        message = f"Preset sync: {len(shared)} shared preset(s)"
        if conflicts:
            message += f" - {len(conflicts)} conflict(s) kept as local"
        self.lbl_status_msg.setText(message)

    def _preset_fallback_path(self):
        if self.project_path:
            return os.path.join(
                os.path.dirname(os.path.abspath(self.project_path)),
                ".anime_ai_studio", "export_presets.json")
        return os.path.abspath(
            os.path.join(".anime_ai_studio", "export_presets.json"))

    def _bin_names(self):
        if self.project is None:
            return []
        return list(self.project.settings.get("media_bins_order", []))

    def refresh_bin_combo(self):
        if not hasattr(self, "bin_combo"):
            return
        current = self.bin_combo.currentData() or "all"
        self.bin_combo.blockSignals(True)
        self.bin_combo.clear()
        self.bin_combo.addItem("All Bins", "all")
        self.bin_combo.addItem("Unassigned", "unassigned")
        for name in self._bin_names():
            self.bin_combo.addItem(name, name)
        index = self.bin_combo.findData(current)
        self.bin_combo.setCurrentIndex(max(0, index))
        self.bin_combo.blockSignals(False)
        mapping = (self.project.settings.get("media_bins", {})
                   if self.project else {})
        self.media_bin.set_bins(mapping)
        self.media_bin.set_bin_filter(self.bin_combo.currentData())
        if hasattr(self, "bin_list"):
            self.bin_list.set_bins(self._bin_names())

    def bin_menu(self, position):
        item = self.bin_list.itemAt(position)
        if item is None:
            return
        path = item.data(0, Qt.UserRole) or ""
        if not path:
            return
        menu = QMenu(self)
        menu.addAction("Rename...", lambda: self.prompt_rename_bin(path))
        menu.addAction("New Child...", lambda: self.prompt_new_child_bin(path))
        move = menu.addMenu("Move to")
        move.addAction("Root", lambda: self.move_bin(path, ""))
        for name in self._bin_names():
            if name == path or name.startswith(path + "/"):
                continue
            move.addAction(
                name, lambda target=name: self.move_bin(path, target))
        menu.addSeparator()
        menu.addAction("Delete", lambda: self.prompt_delete_bin(path))
        menu.exec(self.bin_list.viewport().mapToGlobal(position))

    def prompt_rename_bin(self, path):
        leaf = path.rsplit("/", 1)[-1]
        name, ok = QInputDialog.getText(
            self, "Rename bin", "New name:", text=leaf)
        if ok and name.strip() and name.strip() != leaf:
            parent = path.rsplit("/", 1)[0] if "/" in path else ""
            self.rename_bin_path(
                path, f"{parent}/{name.strip()}".strip("/"))

    def prompt_new_child_bin(self, path):
        name, ok = QInputDialog.getText(
            self, "New child bin", "Child name:")
        if ok and name.strip():
            self.add_bin_path(f"{path}/{name.strip()}")

    def prompt_delete_bin(self, path):
        answer = QMessageBox.question(
            self, "Delete bin",
            f"Delete bin '{path}' and its children?\n"
            "Media will move to the parent or Unassigned.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.delete_bin_path(path)

    def _after_bin_settings(self):
        self.refresh_bin_combo()
        self.media_bin.set_bins(
            self.project.settings.get("media_bins", {}))

    def _commit_bin_settings(self, before, label):
        after = copy.deepcopy(self.project.settings)
        self.undo_stack.do(
            ProjectSettingsCommand(
                self.project, before, after, label,
                self._after_bin_settings),
            self.timeline)
        if self.project_path:
            try:
                append_bin_history(
                    self.project_path, label, before, after)
            except OSError:
                pass

    def record_settings_history(self, action, before):
        if not self.project_path or self.project is None:
            return
        if before == self.project.settings:
            return
        try:
            append_settings_history(
                self.project_path, action, before,
                copy.deepcopy(self.project.settings))
        except OSError:
            pass

    def open_settings_history(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Settings history", "Save the project first.")
            return
        entries = settings_history_entries(self.project_path)
        if not entries:
            QMessageBox.information(
                self, "Settings history", "No persisted setting changes.")
            return
        dialog = SettingsHistoryDialog(entries, self)
        if dialog.exec() != QDialog.Accepted:
            return
        entry = restore_settings_history(
            self.project_path, dialog.selected_index)
        if entry is None:
            return
        self.project.settings.update(entry.get("before", {}))
        self._apply_sequence_output(self.project.settings)
        self._after_bin_settings()
        self._store_active_sequence()
        self.lbl_status_msg.setText(
            f"Restored settings before: {entry.get('action', 'change')}")

    def export_settings_history(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Settings history", "Save the project first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export settings history",
            "settings_history.json", "JSON (*.json)")
        if not path:
            return
        try:
            export_settings_entries(
                path, settings_history_entries(self.project_path))
        except OSError as exc:
            QMessageBox.warning(self, "Export settings history", str(exc))
            return
        self.lbl_status_msg.setText("Settings history exported")

    def import_settings_history(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Settings history", "Save the project first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import settings history", "", "JSON (*.json)")
        if not path:
            return
        try:
            items = import_settings_entries(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Import settings history", str(exc))
            return
        if not items:
            QMessageBox.information(
                self, "Import settings history", "No valid entries.")
            return
        try:
            count = append_settings_entries(self.project_path, items)
        except OSError as exc:
            QMessageBox.warning(self, "Import settings history", str(exc))
            return
        self.lbl_status_msg.setText(f"Imported {count} settings snapshot(s)")

    def _apply_bin_snapshot(self, before):
        self.project.settings["media_bins"] = dict(
            before.get("media_bins", {}))
        self.project.settings["media_bins_order"] = list(
            before.get("media_bins_order", []))
        self.undo_stack = UndoStack()
        self._after_bin_settings()
        self._store_active_sequence()

    def open_bin_history(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Bin history", "Save the project first.")
            return
        entries = bin_history_entries(self.project_path)
        if not entries:
            QMessageBox.information(
                self, "Bin history", "No persisted bin operations.")
            return
        dialog = BinHistoryDialog(entries, self)
        if dialog.exec() != QDialog.Accepted:
            return
        entry = restore_bin_history(
            self.project_path, dialog.selected_index)
        if entry is None:
            return
        self._apply_bin_snapshot(entry.get("before", {}))
        self.lbl_status_msg.setText(
            f"Restored {entry.get('action', 'bin change')}")

    def restore_last_bin_state(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Bin history", "Save the project first.")
            return
        entry = pop_bin_history(self.project_path)
        if not entry:
            QMessageBox.information(
                self, "Bin history", "No persisted bin operation.")
            return
        before = entry.get("before", {})
        self.project.settings["media_bins"] = dict(
            before.get("media_bins", {}))
        self.project.settings["media_bins_order"] = list(
            before.get("media_bins_order", []))
        self.undo_stack = UndoStack()
        self._after_bin_settings()
        self._store_active_sequence()
        self.lbl_status_msg.setText(
            f"Restored bin state before: {entry.get('action', 'change')}")

    def add_bin_path(self, path):
        path = "/".join(part for part in path.split("/") if part)
        if not path:
            return
        before = copy.deepcopy(self.project.settings)
        order = self._bin_names()
        if path not in order:
            order.append(path)
        self.project.settings["media_bins_order"] = order
        self._commit_bin_settings(before, "Add media bin")

    def rename_bin_path(self, old, new):
        if not old or not new or old == new:
            return
        before = copy.deepcopy(self.project.settings)
        order = []
        for name in self._bin_names():
            if name == old or name.startswith(old + "/"):
                name = new + name[len(old):]
            if name not in order:
                order.append(name)
        mapping = dict(self.project.settings.get("media_bins", {}))
        for path, value in list(mapping.items()):
            if value == old or value.startswith(old + "/"):
                mapping[path] = new + value[len(old):]
        self.project.settings["media_bins_order"] = order
        self.project.settings["media_bins"] = mapping
        self._commit_bin_settings(before, "Rename media bin")

    def delete_bin_path(self, path):
        if not path:
            return
        before = copy.deepcopy(self.project.settings)
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        order = [name for name in self._bin_names()
                 if name != path and not name.startswith(path + "/")]
        mapping = dict(self.project.settings.get("media_bins", {}))
        for media_path, value in list(mapping.items()):
            if value == path or value.startswith(path + "/"):
                if parent:
                    mapping[media_path] = parent
                else:
                    mapping.pop(media_path, None)
        self.project.settings["media_bins_order"] = order
        self.project.settings["media_bins"] = mapping
        self._commit_bin_settings(before, "Delete media bin")

    def move_bin(self, path, destination):
        if path == destination or destination.startswith(path + "/"):
            return
        leaf = path.rsplit("/", 1)[-1]
        new = f"{destination}/{leaf}".strip("/")
        self.rename_bin_path(path, new)

    def new_media_bin(self):
        if self.project is None:
            return
        name, ok = QInputDialog.getText(self, "New media bin", "Bin name:")
        name = name.strip()
        if not ok or not name:
            return ""
        self.add_bin_path(name)
        self.lbl_status_msg.setText(f"Created media bin: {name}")
        return name

    def _new_bin_for(self, path):
        name = self.new_media_bin()
        if name:
            self.assign_media_bin(path, name)

    def assign_media_bin(self, path, name):
        if self.project is None or not path:
            return
        before = copy.deepcopy(self.project.settings)
        mapping = dict(self.project.settings.get("media_bins", {}))
        if name:
            mapping[os.path.abspath(path)] = name
        else:
            mapping.pop(os.path.abspath(path), None)
        self.project.settings["media_bins"] = mapping
        self._commit_bin_settings(before, "Assign media bin")

    def media_bin_menu(self, position):
        item = self.media_bin.itemAt(position)
        if item is None:
            return
        path = item.data(Qt.UserRole)
        self.media_bin.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction(
            "Add to Timeline at Playhead",
            lambda: self.add_media_to_timeline(path))
        menu.addAction(
            "Open in Source Monitor",
            lambda: self.open_source_monitor(path))
        menu.addSeparator()
        assign = menu.addMenu("Move to Bin")
        for name in self._bin_names():
            assign.addAction(
                name, lambda n=name: self.assign_media_bin(path, n))
        assign.addSeparator()
        assign.addAction("New Bin...", lambda: self._new_bin_for(path))
        menu.addAction(
            "Remove from Bin", lambda: self.assign_media_bin(path, ""))
        menu.addSeparator()
        reveal = menu.addAction(
            "Reveal in Folder", lambda: self.reveal_media(path))
        reveal.setEnabled(bool(path and os.path.exists(path)))
        menu.addAction(
            "Properties...", lambda: self.media_properties(path))
        menu.addSeparator()
        menu.addAction(
            "Remove from Library",
            lambda: self.remove_media_from_library(path))
        menu.exec(self.media_bin.viewport().mapToGlobal(position))

    def reveal_media(self, path):
        folder = os.path.dirname(os.path.abspath(path))
        if os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def media_properties(self, path):
        lines = [os.path.basename(path), path]
        try:
            info = probe(path)
            if info.get("width") and info.get("height"):
                lines.append(
                    f"Resolution: {info['width']} x {info['height']}")
            if info.get("fps"):
                lines.append(f"Frame rate: {info['fps']:.2f} fps")
            if info.get("duration"):
                lines.append(f"Duration: {info['duration']:.1f}s")
            lines.append(
                "Audio: yes" if info.get("has_audio") else "Audio: no")
        except Exception:
            lines.append("Could not probe this file.")
        if os.path.exists(path):
            lines.append(
                f"Size: {os.path.getsize(path) / 1048576:.1f} MB")
        else:
            lines.append("File is offline (missing).")
        QMessageBox.information(
            self, "Media Properties", "\n".join(lines))

    def remove_media_from_library(self, path):
        """Remove from the bin only; the file on disk is untouched."""
        for index in range(self.media_bin.count()):
            if self.media_bin.item(index).data(Qt.UserRole) == path:
                self.media_bin.takeItem(index)
                break
        if path in self.media_bin.bin_map:
            self.assign_media_bin(path, "")
        self._update_media_empty()
        self.lbl_status_msg.setText(
            f"Removed {os.path.basename(path)} from library "
            "(file kept on disk)")

    def import_media(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import media", "",
            "Media (*.mp4 *.mov *.mkv *.webm *.png *.jpg *.jpeg *.webp *.wav *.mp3 *.m4a)")
        for path in paths:
            self.media_bin.add_media(path)

    def _selected_source_path(self) -> str:
        item = self.media_bin.currentItem() if hasattr(
            self, "media_bin") else None
        if item is not None:
            path = str(item.data(Qt.UserRole) or "")
            if path:
                return path
        if self.selected_id:
            clip = self.timeline.find(self.selected_id)
            if clip is not None:
                return clip.source_path
        return ""

    def _monitor_mode_changed(self, index):
        source = index == 1
        self._source_mode = source
        if not source:
            self._source_timer.stop()
            if hasattr(self, "btn_play"):
                self.btn_play.setText("Play")
            if hasattr(self, "scrub"):
                self.scrub.blockSignals(True)
                duration = max(0.001, float(self.timeline.duration or 0.0))
                self.scrub.setValue(int(
                    self.canvas.playhead / duration * 1000))
                self.scrub.blockSignals(False)
        for name in ("btn_scopes", "btn_safe", "btn_composite",
                     "preview_quality", "lbl_aspect", "lbl_nested",
                     "lbl_monitor"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not source)
        if source:
            self.show_source_mode()
        else:
            self.lbl_monitor.setText("PROGRAM")
            self.refresh_preview()

    def _source_frame(self, path, seconds):
        if os.path.splitext(path)[1].lower() in (
                ".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            return QPixmap(path)
        frame = os.path.join(
            __import__("tempfile").gettempdir(), "aas_source_frame.png")
        try:
            subprocess.run(
                [tool_path("ffmpeg"), "-y", "-ss", f"{max(0.0, seconds):.3f}",
                 "-i", path, "-frames:v", "1", frame],
                check=True, capture_output=True)
            return QPixmap(frame)
        except Exception:
            return QPixmap()

    def _source_seek(self, seconds):
        if not self._source_path:
            return
        self._source_time = max(
            0.0, min(self._source_duration, float(seconds)))
        pixmap = self._source_frame(self._source_path, self._source_time)
        if not pixmap.isNull():
            target = self.preview.size()
            self.preview.setPixmap(pixmap.scaled(
                max(1, target.width() - 8), max(1, target.height() - 8),
                Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.lbl_time.setText(self._format(self._source_time))
        self.scrub.blockSignals(True)
        self.scrub.setValue(int(
            self._source_time / max(0.001, self._source_duration) * 1000))
        self.scrub.blockSignals(False)

    def _source_tick(self):
        if not self._source_mode:
            self._source_timer.stop()
            return
        if self._source_time >= self._source_duration - 0.05:
            self._source_timer.stop()
            self.btn_play.setText("Play")
            return
        self._source_seek(self._source_time + 0.2)

    def show_source_mode(self):
        path = self._selected_source_path()
        if not path or not os.path.exists(path):
            self.lbl_status_msg.setText(
                "Select media or a clip to open the Source monitor")
            self.monitor_tabs.setCurrentIndex(0)
            return
        self._source_path = path
        try:
            self._source_duration = max(
                0.1, float(probe(path).get("duration", 0.0) or 0.0))
        except Exception:
            self._source_duration = 10.0
        if os.path.splitext(path)[1].lower() in (
                ".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            self._source_duration = 10.0
        self.scrub.blockSignals(True)
        self.scrub.setRange(0, 1000)
        self.scrub.blockSignals(False)
        self._source_seek(0.0)
        self.lbl_monitor.setText("SOURCE")
        self.lbl_status_msg.setText(f"Source: {os.path.basename(path)}")

    def open_selected_source(self):
        self.monitor_tabs.setCurrentIndex(1)
        self.show_source_mode()

    def open_source_monitor(self, path):
        path = ""
        item = self.media_bin.currentItem() if hasattr(
            self, "media_bin") else None
        if item is not None:
            path = str(item.data(Qt.UserRole) or "")
        if not path and self.selected_id:
            clip = self.timeline.find(self.selected_id)
            if clip is not None:
                path = clip.source_path
        self.open_source_monitor(path)

    def open_source_monitor(self, path):
        if not path or not os.path.exists(path):
            return
        dialog = SourceMonitorDialog(path, self.project.settings, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self.source_edit(path, dialog.mode, dialog.in_point,
                         dialog.out_point)

    def source_edit(self, path, mode, in_point=0.0, out_point=None):
        at = max(0.0, self.canvas.playhead)
        track = int(self.track_combo.currentData() or 0)
        clip = self._clip_from_path(path, at, track)
        if out_point is not None and out_point > in_point + 0.05:
            clip.in_point = max(0.0, float(in_point))
            clip.duration = max(0.05, float(out_point) - clip.in_point)
        duration = clip.duration
        end = at + duration
        before = copy.deepcopy(self.timeline.clips)
        if mode == "insert":
            for other in list(self.timeline.clips):
                if other.track != track:
                    continue
                if other.start < at < other.end:
                    right = other.split(at)
                    if right:
                        right.start += duration
                        self.timeline.add(right)
                elif other.start >= at - 0.001:
                    other.start += duration
        for other in list(self.timeline.clips):
            if other.track != track or other.id == clip.id:
                continue
            if other.end <= at + 0.001 or other.start >= end - 0.001:
                continue
            if other.start < at and other.end > end:
                right = other.split(end)
                other.trim_end(at)
                if right:
                    self.timeline.add(right)
            elif other.start < at < other.end:
                other.trim_end(at)
            elif other.start < end < other.end:
                right = other.split(end)
                if right:
                    right.start = end
                    self.timeline.add(right)
                self.timeline.clips.remove(other)
            else:
                self.timeline.clips.remove(other)
        self.timeline.add(clip)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(
                before, after,
                "Insert source" if mode == "insert" else "Overwrite source"),
            self.timeline)
        self._touch()
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.set_timeline(self.timeline)
        self._load_timeline_thumbnails()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Source {mode} at {self._format(at)}")

    def _clip_from_path(self, path, start, track):
        ext = os.path.splitext(path)[1].lower()
        audio = ext in (".wav", ".mp3", ".m4a", ".flac", ".ogg")
        image = ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        try:
            duration = float(probe(path).get("duration", 0.0) or 3.0)
        except Exception:
            duration = 5.0 if image else 3.0
        if image:
            duration = 5.0
        return TimelineClip(
            source_path=path, start=max(0.0, start),
            duration=max(0.2, duration),
            track=2 if audio else max(0, min(1, track)),
            name=os.path.basename(path),
            media_type="audio" if audio else ("image" if image else "video"),
            role="audio" if audio else "video", linked_audio=path if audio else None)

    def _check_resolution_mismatch(self, path):
        """Prompt when dropped video resolution differs from project."""
        suffix = os.path.splitext(path)[1].lower()
        if suffix not in (".mp4", ".mov", ".mkv", ".webm", ".avi",
                          ".m4v"):
            return
        if not os.path.exists(path):
            return
        try:
            info = probe(path)
        except Exception:
            return
        media_w = int(info.get("width") or 0)
        media_h = int(info.get("height") or 0)
        if not media_w or not media_h:
            return
        from core.editor.shell import (match_project_to_media,
                                       mismatch_decision)
        from core.preferences import load_preferences, save_preferences
        prefs = load_preferences()
        project_w = int(self.project.settings.get("width", 1920))
        project_h = int(self.project.settings.get("height", 1080))
        decision = mismatch_decision(
            project_w, project_h, media_w, media_h,
            prefs.get("mismatch_action", "ask"))
        if decision == "none":
            return
        if decision == "prompt":
            from ui.dialogs.shell_dialogs import MismatchDialog
            dialog = MismatchDialog(
                project_w, project_h, media_w, media_h,
                float(info.get("fps") or 0.0),
                theme=self.theme_name, parent=self)
            dialog.exec()
            decision = dialog.decision
            if dialog.remember_choice():
                prefs["mismatch_action"] = decision
                try:
                    save_preferences(prefs)
                except OSError:
                    pass
        if decision == "match":
            match_project_to_media(
                self.project.settings, media_w, media_h,
                float(info.get("fps") or 0.0))
            self._apply_sequence_output({
                "width": self.project.settings["width"],
                "height": self.project.settings["height"],
                "fps": self.project.settings.get("fps", 30),
                "crossfade": self.project.settings.get(
                    "crossfade", 0.0),
                "quality_preset": self.project.settings.get(
                    "quality_preset", "Standard (1080p)"),
                "encoder": self.project.settings.get(
                    "encoder", "libx264"),
                "export_presets": dict(
                    self.project.settings.get("export_presets", {}))})
            self._store_active_sequence()
            self.timelineApplied.emit()
            self.lbl_status_msg.setText(
                f"Project matched to media: {media_w} x {media_h}")

    def add_media_to_timeline(self, path, start=None, track=None):
        if not path:
            return
        self._check_resolution_mismatch(path)
        if track is None:
            track = int(self.track_combo.currentData() or 0)
        clip = self._clip_from_path(
            path, self.canvas.playhead if start is None else start, track)
        if self.timeline.overlap_for(clip) is not None:
            QMessageBox.information(
                self, "Overlap", "That track already has a clip at this position.")
            return
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.selected_ids = {clip.id}
        self._load_timeline_thumbnails()
        self.refresh_preview()

    def on_asset_dropped(self, asset_id, start, track):
        """Apply a dragged pack asset at the drop position."""
        from core.assets.application import apply_asset
        from core.assets.registry import AssetRegistry
        asset = AssetRegistry().get(str(asset_id))
        if asset is None:
            self.lbl_status_msg.setText(f"Unknown asset: {asset_id}")
            return
        before = copy.deepcopy(self.timeline.clips)
        working = copy.deepcopy(self.timeline)
        try:
            message = apply_asset(working, asset, at=float(start))
        except Exception as exc:
            self.lbl_status_msg.setText(f"Asset failed: {exc}")
            return
        self.undo_stack.do(
            ReplaceTimeline(before, working.clips,
                            f"Drop {asset.name}"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(message)

    def on_media_dropped(self, path, start, track):
        self.add_media_to_timeline(path, start, track)

    def select_all_clips(self):
        ids = {clip.id for clip in self.timeline.clips
               if clip.track not in self.timeline.locked_tracks}
        self.canvas.selected_ids = ids
        self.selected_id = next(iter(ids), None)
        self.canvas.selected_id = self.selected_id
        self.canvas.update()
        self._refresh_inspector()

    def copy_clip(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None:
            return
        self._clipboard = clip.to_dict()
        self.canvas.clipboard_available = True

    def paste_clip(self):
        if not self._clipboard:
            return
        clip = TimelineClip.from_dict(self._clipboard)
        clip.start = self.canvas.playhead
        clip.track = (int(self.track_combo.currentData() or 0)
                      if clip.role == "video" else clip.track)
        if self.timeline.overlap_for(clip) is not None:
            # Move past the conflicting clip instead of failing silently.
            clip.start = max((c.end for c in self.timeline.clips
                              if c.track == clip.track), default=clip.start)
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.selected_ids = {clip.id}
        self.canvas.set_timeline(self.timeline)

    def set_proxy_quality(self, width):
        width = int(width)
        if width not in (360, 540, 720):
            return
        self.project.settings["proxy_width"] = width
        self._frame_cache.clear()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Proxy quality: {width}p; build proxies to apply")

    def build_proxies(self):
        if self._proxy_worker is not None:
            return
        sources = sorted({
            clip.source_path for clip in self.timeline.clips
            if clip.role != "caption" and clip.media_type == "video"
            and clip.source_path and os.path.exists(clip.source_path)})
        if not sources:
            QMessageBox.information(
                self, "Proxies", "Add a video clip first.")
            return
        project_path = self.project_path or os.path.abspath("project.json")
        width = int(self.project.settings.get("proxy_width", 540) or 540)
        worker = ProxyWorker(project_path, sources, width=width, parent=self)
        worker.done.connect(self._proxies_done)
        worker.failed.connect(self._proxies_failed)
        worker.finished.connect(worker.deleteLater)
        self._proxy_worker = worker
        worker.start()

    def _proxies_done(self, count):
        self._proxy_worker = None
        self._frame_cache.clear()
        self.refresh_preview()
        self._refresh_proxy_status()
        QMessageBox.information(
            self, "Proxies", f"Built {count} preview proxy file(s).")

    def _refresh_proxy_status(self):
        if not self.project_path:
            return
        sources = sorted({clip.source_path for clip in self.timeline.clips
                          if clip.media_type == "video" and clip.source_path})
        width = int(self.project.settings.get("proxy_width", 540) or 540)
        manifest = proxy_manifest(self.project_path, sources, width)
        self.lbl_status_msg.setText(
            f"Proxies {width}p: {manifest['ready']}/{manifest['total']} ready"
            + (f", {manifest['missing']} missing"
               if manifest["missing"] else ""))

    def _proxies_failed(self, message):
        self._proxy_worker = None
        QMessageBox.warning(self, "Proxies", message)

    def _clip_angle_offset(self, clip):
        if not clip.angles:
            return 0.0
        index = max(0, min(len(clip.angles) - 1, clip.angle_index))
        offsets = getattr(clip, "angle_offsets", []) or []
        return float(offsets[index]) if index < len(offsets) else 0.0

    def _start_proxy_build(self):
        """Build low-resolution playback proxies off the UI thread."""
        if not self.project_path:
            return
        sources = []
        for clip in self.timeline.clips:
            if (clip.media_type == "video" and clip.source_path
                    and os.path.exists(clip.source_path)
                    and clip.source_path not in sources):
                sources.append(clip.source_path)

        def build():
            for source in sources:
                try:
                    width = int(self.project.settings.get(
                        "proxy_width", 540) or 540)
                    build_proxy(self.project_path, source, width)
                except Exception:
                    continue

        if sources:
            threading.Thread(target=build, daemon=True).start()

    def _preview_source(self, clip):
        source = clip.source_path
        if clip.angles:
            index = max(0, min(len(clip.angles) - 1, clip.angle_index))
            if clip.angles[index] and os.path.exists(clip.angles[index]):
                source = clip.angles[index]
        if not self.project_path or clip.media_type != "video":
            return source
        try:
            width = int(self.project.settings.get("proxy_width", 540) or 540)
            proxy = proxy_path(self.project_path, source, width)
        except OSError:
            return source
        return proxy if os.path.exists(proxy) else source

    EFFECT_PRESETS = {
        "Brighten": {"brightness": 0.12},
        "Cinematic": {"contrast": 1.12, "saturation": 0.88},
        "Soft fade": {"fade_in": 0.4, "fade_out": 0.4},
        "Punchy": {"contrast": 1.2, "saturation": 1.15},
        "Reset effects": {"brightness": 0.0, "contrast": 1.0,
                          "saturation": 1.0, "fade_in": 0.0,
                          "fade_out": 0.0},
    }

    def preset_preview(self):
        pixmap = self.preview.pixmap()
        if pixmap is not None and not pixmap.isNull():
            return pixmap
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is not None and clip.media_type == "image":
            candidate = QPixmap(clip.source_path)
            if not candidate.isNull():
                return candidate
        return None

    def open_tour(self):
        AssembleTourDialog(self).exec()

    def edit_character_voices(self):
        current = json.dumps(
            self.project.settings.get("character_voices", {}), indent=2)
        text, ok = QInputDialog.getMultiLineText(
            self, "Character voices",
            "Map character names to TTS voices (JSON):", current)
        if not ok:
            return
        try:
            mapping = json.loads(text)
            if not isinstance(mapping, dict):
                raise ValueError("Expected a JSON object.")
        except (ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Character voices", str(exc))
            return
        self.project.settings["character_voices"] = mapping
        self._touch()
        self.lbl_status_msg.setText(
            f"Character voices: {len(mapping)} mapping(s)")

    def choose_music_bed(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose music bed", "",
            "Audio (*.wav *.mp3 *.m4a *.flac *.ogg)")
        if not path:
            return
        self.project.settings["music_bed"] = {
            "path": os.path.abspath(path), "volume": 0.12}
        self._touch()
        self.lbl_status_msg.setText(
            f"Music bed: {os.path.basename(path)} (Auto Edit will add it)")

    def add_sfx_cue(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose sound effect", "",
            "Audio (*.wav *.mp3 *.m4a *.flac *.ogg)")
        if not path:
            return
        cues = self.project.settings.setdefault("sfx_cues", [])
        cues.append({
            "path": os.path.abspath(path),
            "time": round(max(0.0, self.canvas.playhead), 3),
            "volume": 0.7,
        })
        self._touch()
        self.lbl_status_msg.setText(
            f"SFX added at {self.canvas.playhead:.2f}s")

    def open_agent(self):
        if self.project is None or not self.timeline.clips:
            QMessageBox.information(
                self, "Recap Copilot", "Add media and clips first.")
            return
        if self._agent_dock is None:
            dialog = AgentDialog(self, self)
            dialog.setWindowFlags(Qt.Widget)
            dock = QDockWidget("Recap Copilot", self.window())
            dock.setObjectName("agentDock")
            dock.setAllowedAreas(
                Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
            dock.setWidget(dialog)
            dock.setMinimumWidth(360)
            dock.setMaximumWidth(420)
            dock.resize(390, 780)
            self.window().addDockWidget(Qt.RightDockWidgetArea, dock)
            self._inspector_was_visible = self.inspector_panel.isVisible()
            self.inspector_panel.hide()
            dock.visibilityChanged.connect(
                self._on_agent_dock_visibility)
            self._agent_dock = dock
        self._agent_dock.show()
        self._agent_dock.raise_()

    def _on_agent_dock_visibility(self, visible):
        if hasattr(self, "inspector_panel"):
            self.inspector_panel.setVisible(
                not visible and getattr(self, "_inspector_was_visible", True))
        self._apply_responsive_layout()

    def _apply_responsive_layout(self, force_compact=None):
        compact = (bool(force_compact) if force_compact is not None
                   else self.width() < 1500)
        for name in ("btn_title", "btn_snap", "btn_fit",
                     "btn_audition", "btn_fullscreen", "btn_stop",
                     "btn_loop", "btn_delete", "btn_source",
                     # Transport/monitor overflow at 1366x768: meter,
                     # scopes/safe toggles and fit label hide first;
                     # playback controls and timecode always stay.
                     "master_meter", "btn_scopes", "btn_safe",
                     "lbl_monitor", "lbl_aspect"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact)
        if hasattr(self, "btn_overflow"):
            self.btn_overflow.setVisible(compact)
        if hasattr(self, "workspace_tabs"):
            self.workspace_tabs.setVisible(not compact)
        if hasattr(self, "workspace_combo"):
            if compact:
                self.workspace_combo.blockSignals(True)
                self.workspace_combo.setCurrentIndex(
                    self.workspace_tabs.currentIndex())
                self.workspace_combo.blockSignals(False)
            self.workspace_combo.setVisible(compact)
        if hasattr(self, "btn_export"):
            self.btn_export.setText("Export")
        if compact and hasattr(self, "canvas"):
            heights = [min(40, height) for height in self.canvas.track_heights]
            if heights != self.canvas.track_heights:
                self.canvas.track_heights = heights
                self.canvas.setMinimumHeight(
                    RULER_H + sum(heights)
                    + TRACK_GAP * (len(heights) - 1) + 8)
                self.canvas.update()
        if hasattr(self, "inspector_panel"):
            dock_open = (self._agent_dock is not None
                         and self._agent_dock.isVisible())
            requested = (getattr(self, "_inspector_was_visible", True)
                         and self.selected_id is not None)
            show = bool(requested and self.btn_inspector.isChecked()
                        and not dock_open)
            self.inspector_panel.setVisible(show)
            if hasattr(self, "upper_splitter"):
                sizes = self.upper_splitter.sizes()
                total = sum(sizes) or self.upper_splitter.width()
                asset = max(340, sizes[0] if sizes else 380)
                if compact:
                    asset = min(asset, 380)
                if show:
                    self.upper_splitter.setSizes([
                        asset, max(380, total - asset - 320), 320])
                else:
                    self.upper_splitter.setSizes([
                        asset, max(380, total - asset), 0])
            for name in ("btn_inspector", "btn_inspector_compact"):
                button = getattr(self, name, None)
                if button is not None and button.isChecked() != show:
                    button.blockSignals(True)
                    button.setChecked(show)
                    button.blockSignals(False)

    def _save_splitter_sizes(self, *_args):
        if not hasattr(self, "upper_splitter"):
            return
        self.project.settings["editor_splitter"] = list(
            self.upper_splitter.sizes())

    def _restore_splitter_sizes(self):
        sizes = self.project.settings.get("editor_splitter")
        if (isinstance(sizes, list) and len(sizes) == 3
                and all(isinstance(value, int) and value >= 0
                        for value in sizes)
                and sum(sizes) > 100):
            self.upper_splitter.setSizes(sizes)

    def toggle_inspector(self, checked):
        self._inspector_was_visible = bool(checked)
        for name in ("btn_inspector", "btn_inspector_compact"):
            button = getattr(self, name, None)
            if button is not None and button.isChecked() != bool(checked):
                button.blockSignals(True)
                button.setChecked(bool(checked))
                button.blockSignals(False)
        if hasattr(self, "inspector_panel"):
            self.inspector_panel.setVisible(bool(checked))
            if checked and hasattr(self, "upper_splitter"):
                self.upper_splitter.setSizes([240, 740, 300])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_responsive_layout()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_responsive_layout)
        QTimer.singleShot(0, self._fit_timeline_frame)

    def open_help(self):
        AssembleHelpDialog(self).exec()

    def open_preset_library(self):
        PresetLibraryDialog(self, self, self.preset_preview()).exec()

    def apply_effect_preset(self, name):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track not in (0, 1):
            QMessageBox.information(
                self, "Effects", "Select a video or overlay clip first.")
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.effects.update(self.EFFECT_PRESETS[name])
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, name), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()

    def apply_transition_preset(self, style):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track != 0:
            QMessageBox.information(
                self, "Transitions", "Select a Video-track clip first.")
            return
        base = sorted((c for c in self.timeline.clips
                       if c.role == "video" and c.track == 0),
                      key=lambda c: c.start)
        index = next((i for i, c in enumerate(base) if c.id == clip.id), 0)
        if index == 0:
            QMessageBox.information(
                self, "Transitions", "The first clip has no previous clip.")
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.transition = 0.5
        clip.transition_style = style
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, style), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()

    def apply_caption_text(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "caption":
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.text = self.caption_text.text().strip()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Edit caption"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()

    def apply_audio_volume(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "audio":
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.volume = self.audio_volume.value() / 100.0
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Adjust volume"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def apply_audio_bus(self, _index=None):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "audio":
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.audio_bus = self.audio_bus.currentData() or "dialogue"
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Assign audio bus"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def apply_ducking(self, _value=None):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "audio":
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.duck = self.duck_check.isChecked()
        clip.duck_level = self.duck_depth.value()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Audio ducking"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(
            "Ducking enabled" if clip.duck else "Ducking disabled")

    def apply_transform(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.scale = self.transform_fields["Scale"].value()
        clip.position_x = self.transform_fields["Position X"].value()
        clip.position_y = self.transform_fields["Position Y"].value()
        clip.rotation = self.transform_fields["Rotation"].value()
        clip.opacity = self.transform_fields["Opacity"].value()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Transform clip"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def freeze_frame(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or not clip.source_path:
            QMessageBox.information(
                self, "Freeze frame", "Select a visual clip first.")
            return
        if not os.path.exists(clip.source_path):
            QMessageBox.critical(
                self, "Freeze frame", "Source media was not found.")
            return
        directory = (os.path.join(os.path.dirname(self.project_path),
                                  ".anime_ai_studio", "freeze")
                     if self.project_path else
                     os.path.join(os.getcwd(), "freeze_frames"))
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(
            directory, f"freeze_{int(time.time() * 1000)}.png")
        if clip.media_type == "image":
            shutil.copyfile(clip.source_path, path)
        else:
            source_time = clip.in_point + max(
                0.0, self.canvas.playhead - clip.start) * clip.speed
            try:
                run_ffmpeg([
                    "-ss", f"{max(0.0, source_time):.3f}",
                    "-i", clip.source_path, "-frames:v", "1",
                    "-y", path,
                ])
            except Exception as exc:
                QMessageBox.critical(self, "Freeze frame", str(exc))
                return
        before = copy.deepcopy(self.timeline.clips)
        freeze = TimelineClip(
            path, start=self.canvas.playhead, duration=2.0, track=1,
            name="Freeze Frame", media_type="image")
        self.timeline.add(freeze)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Freeze frame"), self.timeline)
        self.selected_id = freeze.id
        self.selected_ids = {freeze.id}
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.canvas.selected.emit(freeze)
        self.lbl_status_msg.setText("Freeze frame added on Overlay")

    def apply_angle(self, index):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or index < 0 or index >= self.angle_combo.count():
            return
        path = self.angle_combo.itemData(index)
        if not path:
            return
        before = copy.deepcopy(self.timeline.clips)
        at = self.canvas.playhead
        if clip.start + 0.05 < at < clip.end - 0.05:
            right = self.timeline.split(clip.id, at)
            target = right or clip
        else:
            target = clip
        target.source_path = path
        target.angle_index = index
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Cut to camera angle"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Angle cut to {self.angle_combo.currentText()}")

    def add_angles(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add camera angles", "",
            "Video (*.mp4 *.mov *.mkv *.avi *.webm);;All files (*)")
        if not paths:
            return
        before = copy.deepcopy(self.timeline.clips)
        if not clip.angles:
            clip.angles.append(clip.source_path)
        for path in paths:
            if path not in clip.angles:
                clip.angles.append(path)
        clip.angle_index = max(0, len(clip.angles) - 1)
        clip.source_path = clip.angles[clip.angle_index]
        while len(clip.angle_offsets) < len(clip.angles):
            clip.angle_offsets.append(0.0)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Add multicam angles"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(f"{len(clip.angles)} camera angles")

    def open_multicam_viewer(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or len(clip.angles) < 2:
            QMessageBox.information(
                self, "Multicam", "Add at least two camera angles first.")
            return
        dialog = MulticamViewerDialog(
            clip.angles, clip.in_point, self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_index >= 0:
            self.angle_combo.setCurrentIndex(dialog.selected_index)

    def sync_angles(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or len(clip.angles) < 2:
            QMessageBox.information(
                self, "Sync angles", "Add at least two camera angles first.")
            return
        if self._sync_worker is not None:
            return
        worker = MulticamSyncWorker(
            clip.angles, clip.in_point,
            min(30.0, max(1.0, clip.duration * clip.speed)), self)
        worker.done.connect(self._sync_done)
        worker.failed.connect(self._sync_failed)
        worker.finished.connect(worker.deleteLater)
        self._sync_worker = worker
        self.lbl_status_msg.setText("Aligning camera angles by audio...")
        worker.start()

    def _sync_done(self, offsets):
        self._sync_worker = None
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or not offsets:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.angle_offsets = [round(float(value), 3) for value in offsets]
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Sync camera angles"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(
            "Angle offsets: " + ", ".join(
                f"{value:+.2f}s" for value in clip.angle_offsets))
        self.refresh_preview()

    def _sync_failed(self, message):
        self._sync_worker = None
        self.lbl_status_msg.setText("Angle sync failed")
        QMessageBox.warning(self, "Sync angles", message)

    def begin_tracking(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            QMessageBox.information(
                self, "Motion tracking", "Select a visual clip first.")
            return
        if clip.track != 1:
            QMessageBox.information(
                self, "Motion tracking",
                "Tracking writes overlay position keyframes. "
                "Select a clip on the Overlay track.")
            return
        pixmap = self.preview.pixmap()
        if pixmap is None or pixmap.isNull():
            QMessageBox.information(
                self, "Motion tracking", "Move the playhead onto the clip.")
            return
        self._track_clip = clip
        self._track_pick_active = True
        self.preview.setCursor(Qt.CrossCursor)
        self.lbl_status_msg.setText(
            "Click the point to track in the Program Monitor")

    def eventFilter(self, obj, event):
        if (obj is self.preview
                and getattr(self, "_track_pick_active", False)
                and event.type() == QEvent.MouseButtonPress):
            pixmap = self.preview.pixmap()
            if pixmap is None or pixmap.isNull():
                return True
            shown = pixmap.scaled(
                self.preview.size(), Qt.KeepAspectRatio,
                Qt.SmoothTransformation)
            offset_x = (self.preview.width() - shown.width()) / 2
            offset_y = (self.preview.height() - shown.height()) / 2
            x = (event.position().x() - offset_x) / max(1, shown.width())
            y = (event.position().y() - offset_y) / max(1, shown.height())
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                return True
            self._track_pick_active = False
            self.preview.unsetCursor()
            self._start_tracking(x, y)
            return True
        return super().eventFilter(obj, event)

    def _start_tracking(self, x, y):
        clip = self._track_clip
        if clip is None or not clip.source_path:
            return
        local_time = max(0.0, self.canvas.playhead - clip.start)
        start = (clip.in_point + self._clip_angle_offset(clip)
                 + local_time * clip.speed)
        remaining = max(0.3, clip.duration - local_time)
        worker = MotionTrackWorker(
            self._preview_source(clip), start, remaining, (x, y), self)
        worker.done.connect(self._track_done)
        worker.failed.connect(self._track_failed)
        worker.finished.connect(worker.deleteLater)
        self._track_worker = worker
        self.lbl_status_msg.setText("Tracking point...")
        worker.start()

    def _track_done(self, points):
        self._track_worker = None
        clip = self._track_clip
        if clip is None or len(points) < 2:
            self.lbl_status_msg.setText("Tracking found too little motion")
            return
        width = int(self.project.settings.get("width", 1080))
        height = int(self.project.settings.get("height", 1920))
        base_x = points[0]["x"]
        base_y = points[0]["y"]
        keyframes = [{
            "time": round(float(item["time"]), 3),
            "x": round((float(item["x"]) - base_x) * width, 2),
            "y": round((float(item["y"]) - base_y) * height, 2),
        } for item in points]
        before = copy.deepcopy(self.timeline.clips)
        clip.position_keyframes = keyframes
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Motion tracking"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(
            f"Tracked {len(keyframes)} position keyframes")

    def _track_failed(self, message):
        self._track_worker = None
        self.lbl_status_msg.setText("Motion tracking failed")
        QMessageBox.warning(self, "Motion tracking", message)

    def apply_blend(self, mode):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or not mode:
            return
        if clip.blend_mode == mode:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.blend_mode = mode
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Change blend mode"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(f"Blend mode: {mode}")

    def apply_speed(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        speed = max(0.25, min(4.0, self.speed_spin.value()))
        if abs(speed - clip.speed) < 0.001:
            return
        source_duration = clip.duration * clip.speed
        before = copy.deepcopy(self.timeline.clips)
        clip.speed = speed
        clip.duration = max(0.1, source_duration / speed)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Change clip speed"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(
            f"Speed {speed:.2f}-- -- {clip.duration:.2f}s")

    def edit_lut(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Load 3D LUT", "", "LUT (*.cube *.3dl);;All files (*)")
        if not path:
            return
        target = path
        if self.project_path:
            directory = os.path.join(
                os.path.dirname(os.path.abspath(self.project_path)),
                ".anime_ai_studio", "luts")
            try:
                os.makedirs(directory, exist_ok=True)
                target = os.path.join(directory, os.path.basename(path))
                if os.path.abspath(path) != os.path.abspath(target):
                    shutil.copyfile(path, target)
            except OSError:
                target = path
        before = copy.deepcopy(self.timeline.clips)
        clip.effects["lut_path"] = target
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Load LUT"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.lbl_status_msg.setText(
            f"LUT: {os.path.basename(target)}")

    def clear_lut(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.effects.pop("lut_path", None)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Clear LUT"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()

    def edit_color_wheels(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        dialog = ColorWheelsDialog(clip.effects, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.effects.update(dialog.values())
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Color wheels"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText("Color wheels applied")

    def edit_color_balance(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        dialog = ColorBalanceDialog(clip.effects, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.effects.update(dialog.values())
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Color balance"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText("Color balance applied")

    def reset_transform(self):
        for name, value in (
            ("Scale", 1.0), ("Position X", 0.0), ("Position Y", 0.0),
            ("Rotation", 0.0), ("Opacity", 1.0),
        ):
            self.transform_fields[name].setValue(value)
        self.apply_transform()

    def apply_inspector_adjust(self, name):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video":
            return
        before = copy.deepcopy(self.timeline.clips)
        slider, _ = self.adjust_sliders[name]
        clip.effects[name] = slider.value() / 100.0
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, f"Adjust {name}"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def bake_speed_ramp(self, clip, points):
        """Bake a stepped speed curve into independent timeline segments."""
        if not points:
            QMessageBox.information(
                self, "Speed ramp", "Add at least one speed point.")
            return
        duration = max(0.05, clip.duration)
        prepared = []
        for point in points:
            time_value = max(0.0, min(duration, float(point.get("time", 0.0))))
            speed = max(0.25, min(4.0, float(point.get("value", 1.0))))
            prepared.append((time_value, speed))
        prepared.sort()
        boundaries = [0.0]
        for time_value, _speed in prepared:
            if time_value > boundaries[-1] + 0.01:
                boundaries.append(time_value)
        if boundaries[-1] < duration:
            boundaries.append(duration)
        def speed_at(time_value):
            speed = clip.speed
            for point_time, point_speed in prepared:
                if point_time <= time_value + 0.001:
                    speed = point_speed
            return speed
        segments = []
        source_cursor = clip.in_point
        base_id = max((item.id for item in self.timeline.clips), default=0)
        for index, (start_offset, end_offset) in enumerate(
                zip(boundaries, boundaries[1:]), 1):
            if end_offset - start_offset <= 0.01:
                continue
            speed = 1.0 if clip.media_type == "image" else speed_at(
                start_offset)
            segment = copy.deepcopy(clip)
            segment.id = base_id + index
            segment.start = clip.start + start_offset
            segment.duration = end_offset - start_offset
            segment.in_point = source_cursor
            segment.speed = speed
            segment.name = f"{clip.name} ({index})"
            segment.transition = 0.0 if index > 1 else clip.transition
            source_cursor += segment.duration * speed
            segments.append(segment)
        before = copy.deepcopy(self.timeline.clips)
        self.timeline.clips = [
            item for item in self.timeline.clips if item.id != clip.id]
        for segment in segments:
            self.timeline.add(segment)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Bake speed ramp"), self.timeline)
        self.selected_id = segments[0].id if segments else None
        self.selected_ids = {self.selected_id} if self.selected_id else set()
        self._touch()
        self.canvas.set_timeline(self.timeline)
        if self.selected_id:
            self.canvas.selected.emit(
                self.timeline.find(self.selected_id))
        self.lbl_status_msg.setText(
            f"Speed ramp baked into {len(segments)} segments")

    def edit_curve(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role == "caption":
            QMessageBox.information(
                self, "Curve editor", "Select an audio or visual clip first.")
            return
        dialog = CurveEditorDialog(clip, self)
        if dialog.exec() != QDialog.Accepted:
            return
        attr, points = dialog.values()
        if attr == "speed_keyframes":
            self.bake_speed_ramp(clip, points)
            return
        before = copy.deepcopy(self.timeline.clips)
        setattr(clip, attr, points)
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Curve keyframes"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()

    def edit_scale_keys(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track != 1:
            QMessageBox.information(
                self, "Scale keyframes", "Select an Overlay-track clip first.")
            return
        dialog = ScaleKeyframesDialog(
            clip.scale_keyframes, self.canvas.playhead - clip.start, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.scale_keyframes = dialog.values()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Scale keyframes"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def edit_position_keys(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track != 1:
            QMessageBox.information(
                self, "Position keyframes",
                "Select an Overlay-track clip first.")
            return
        dialog = PositionKeyframesDialog(
            clip.position_keyframes,
            self.canvas.playhead - clip.start, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.position_keyframes = dialog.values()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Position keyframes"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def edit_opacity_keys(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track != 1:
            QMessageBox.information(
                self, "Opacity keyframes",
                "Select an Overlay-track clip first.")
            return
        dialog = OpacityKeyframesDialog(
            clip.opacity_keyframes, self.canvas.playhead - clip.start, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.opacity_keyframes = dialog.values()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Opacity keyframes"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def edit_volume_keys(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or not (clip.role == "audio" or clip.linked_audio):
            QMessageBox.information(
                self, "Volume keyframes",
                "Select an audio clip or a clip with narration.")
            return
        dialog = VolumeKeyframesDialog(
            clip.volume_keyframes, self.canvas.playhead - clip.start, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.volume_keyframes = dialog.values()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Volume keyframes"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def set_clip_transition(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "video" or clip.track != 0:
            QMessageBox.information(
                self, "Transition", "Select a Video-track clip first.")
            return
        base = sorted((c for c in self.timeline.clips
                       if c.role == "video" and c.track == 0),
                      key=lambda c: c.start)
        index = next((i for i, c in enumerate(base) if c.id == clip.id), 0)
        if index == 0:
            QMessageBox.information(
                self, "Transition", "The first clip has no previous clip.")
            return
        default = (clip.transition if clip.transition is not None
                   else (float(self.project.settings.get("crossfade", 0.0))
                         if self.project else 0.0))
        duration, ok = QInputDialog.getDouble(
            self, "Clip transition",
            "Transition from the previous clip (seconds, 0 = cut):",
            default, 0.0, 3.0, 2)
        if not ok:
            return
        styles = ["fade", "wipeleft", "wiperight", "slideleft",
                  "slideright", "circleopen", "pixelize"]
        style, ok = QInputDialog.getItem(
            self, "Transition style", "Style:", styles,
            max(0, styles.index(clip.transition_style)
                if clip.transition_style in styles else 0), False)
        if not ok:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.transition = duration
        clip.transition_style = style
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Clip transition"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def set_transition(self):
        if self.project is None:
            return
        current = float(self.project.settings.get("crossfade", 0.0) or 0.0)
        value, ok = QInputDialog.getDouble(
            self, "Crossfade", "Crossfade duration in seconds (0 = cuts):",
            current, 0.0, 3.0, 2)
        if not ok:
            return
        self.project.settings["crossfade"] = value
        self.canvas.default_transition = value
        self.canvas.update()
        self.timelineApplied.emit()

    def caption_style(self):
        if self.project is None:
            return
        style = dict(self.project.settings.get("caption_style") or {})
        dialog = CaptionStyleDialog(style, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self.project.settings["caption_style"] = dialog.values()
        self.timelineApplied.emit()

    def edit_caption(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None or clip.role != "caption":
            QMessageBox.information(
                self, "Caption", "Select a caption clip first.")
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "Edit caption", "Caption text:", clip.text)
        if not ok:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.text = text.strip()
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Edit caption"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def edit_effects(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None:
            QMessageBox.information(
                self, "Effects", "Select a video or image clip first.")
            return
        dialog = EffectsDialog(clip.effects, self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.timeline.clips)
        clip.effects.update(dialog.values())
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(ReplaceTimeline(before, after, "Clip effects"),
                           self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def duplicate_clip(self):
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        if clip is None:
            return
        start = clip.end + 0.1
        self.undo_stack.do(
            DuplicateClip(clip.id, start, clip.track), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def transport_back(self):
        if not self.is_playing:
            self._begin_playback(None, direction=-1, rate=1.0)
            return
        if self._play_direction > 0:
            self._begin_playback(None, direction=-1, rate=1.0)
        else:
            self._play_rate = min(4.0, self._play_rate * 2.0)
            self._restart_play_clock()
        self.lbl_status_msg.setText(f"Reverse {self._play_rate:.0f}x")

    def transport_stop(self):
        if self.is_playing:
            self._stop_playback()
        self.lbl_status_msg.setText("Playback stopped")

    def go_start(self):
        if getattr(self, "_source_mode", False):
            self._source_timer.stop()
            self.btn_play.setText("Play")
            self._source_seek(0.0)
            return
        self._stop_playback()
        self.canvas.playhead = 0.0
        self.on_playhead(0.0)
        self.canvas.update()

    def go_end(self):
        if getattr(self, "_source_mode", False):
            self._source_timer.stop()
            self.btn_play.setText("Play")
            self._source_seek(self._source_duration)
            return
        self._stop_playback()
        self.canvas.playhead = self.timeline.duration
        self.on_playhead(self.canvas.playhead)
        self.canvas.update()

    def toggle_fullscreen_preview(self):
        dialog = getattr(self, "_fullscreen_dialog", None)
        if dialog is not None:
            dialog.close()
            self._fullscreen_dialog = None
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Program Monitor")
        dialog.setStyleSheet(('QDialog { background:' + PAINT["ink"] + '; }'))
        dialog.setWindowFlag(Qt.FramelessWindowHint, True)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet(('background:' + PAINT["ink"] + ';'))
        pixmap = self.preview.pixmap()
        if pixmap is not None and not pixmap.isNull():
            target = self.screen().availableGeometry().size()
            label.setPixmap(pixmap.scaled(
                target, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            label.setStyleSheet(('background:' + PAINT["ink"] + '; color:' + PAINT["faint"] + ';'))
            label.setText("No frame at playhead")
        layout.addWidget(label)
        dialog.showFullScreen()
        self._fullscreen_dialog = dialog

    def transport_stop(self):
        self._stop_playback()
        self.canvas.update()
        self.lbl_status_msg.setText("Stopped")

    def transport_play(self):
        if not self.is_playing:
            self._begin_playback(None, direction=1, rate=1.0)
            return
        if self._play_direction < 0:
            self._begin_playback(None, direction=1, rate=1.0)
        else:
            self._play_rate = min(4.0, self._play_rate * 2.0)
            self._restart_play_clock()
        self.lbl_status_msg.setText(f"Forward {self._play_rate:.0f}x")

    def _restart_play_clock(self):
        self._play_start = self.canvas.playhead
        self._play_end = (self.timeline.duration
                          if self._play_direction > 0 else 0.0)
        if self._preview_sound is not None:
            self._preview_sound.stop()
        self._play_clock.restart()

    def step_frame(self, direction):
        fps = int(self.project.settings.get("fps", 30) or 30) if self.project else 30
        if getattr(self, "_source_mode", False):
            self._source_timer.stop()
            self.btn_play.setText("Play")
            self._source_seek(self._source_time + direction / fps)
            return
        self.canvas.playhead = max(
            0.0, self.canvas.playhead + direction / fps)
        self.on_playhead(self.canvas.playhead)
        self.canvas.update()

    def _timeline_fingerprint(self):
        import hashlib
        payload = json.dumps(self.timeline.to_dict(), sort_keys=True,
                             default=str)
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    def _touch(self):
        self._dirty = True
        self.lbl_save_state.setText("Unsaved")
        self._preview_dirty = (
            self._timeline_fingerprint() != self._preview_fingerprint)
        self._update_history_buttons()
        if hasattr(self, "media_bin"):
            self.media_bin.set_used(
                {clip.source_path for clip in self.timeline.clips
                 if clip.source_path})
        if hasattr(self, "caption_list"):
            self.refresh_caption_list()
        self._preview_timeline_cache = None
        if self.sequence_store:
            self._store_active_sequence()

    def toggle_scopes(self, enabled):
        if not hasattr(self, "scope_overlay"):
            return
        self._place_monitor_overlays()
        self.scope_overlay.setVisible(bool(enabled))
        if enabled:
            self.scope_overlay.raise_()
            self._scope_timer.start()
            self.update_scopes()
        else:
            self._scope_timer.stop()

    def update_scopes(self):
        if not hasattr(self, "scope_overlay") or not self.scope_overlay.isVisible():
            return
        pixmap = self.preview.pixmap()
        if pixmap is not None and not pixmap.isNull():
            self.scope_overlay.set_image(pixmap)

    def _place_monitor_overlays(self):
        if hasattr(self, "mpv_preview"):
            self.mpv_preview.setGeometry(self.preview.rect())
        if hasattr(self, "safe_overlay"):
            self.safe_overlay.setGeometry(self.preview.rect())
        if hasattr(self, "scope_overlay"):
            self.scope_overlay.setGeometry(
                max(0, self.preview.width() - 200),
                max(0, self.preview.height() - 120), 190, 110)

    def toggle_safe_areas(self, enabled):
        if not hasattr(self, "safe_overlay"):
            return
        self.safe_overlay.setGeometry(self.preview.rect())
        self.safe_overlay.setVisible(bool(enabled))
        if enabled:
            self.safe_overlay.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_monitor_overlays()

    def build_composite_preview(self):
        if self.project is None or not self.timeline.clips:
            return
        if self._preview_worker is not None:
            return
        if (self._preview_video and os.path.exists(self._preview_video)
                and not self._preview_dirty):
            return
        width = int(self.project.settings.get("width", 1080))
        height = int(self.project.settings.get("height", 1920))
        preview_width = min(480, width)
        preview_height = max(2, int(round(
            preview_width * height / max(1, width))))
        settings = dict(self.project.settings)
        settings.update({
            "width": preview_width,
            "height": preview_height,
            "quality_preset": "Draft",
            "crossfade": float(self.project.settings.get("crossfade", 0.0)),
        })
        preview_timeline = self.timeline
        if not any(clip.role == "audio" for clip in preview_timeline.clips):
            source_timeline = Timeline.from_project(self.project)
            audio_clips = [clip for clip in source_timeline.clips
                           if clip.role == "audio"]
            videos = sorted(
                (clip for clip in preview_timeline.clips
                 if clip.role == "video" and clip.track == 0),
                key=lambda clip: clip.start)
            if audio_clips and videos:
                preview_timeline = Timeline.from_dict(
                    preview_timeline.to_dict())
                for index, audio in enumerate(audio_clips):
                    audio = type(audio).from_dict(audio.to_dict())
                    if index < len(videos):
                        audio.start = videos[index].start
                    preview_timeline.add(audio)
        self._stop_playback()
        self.btn_composite.setEnabled(False)
        self.btn_composite.setText("Building-----")
        self.lbl_status_msg.setText("Building composite preview-----")
        worker = PreviewRenderWorker(preview_timeline, settings, self)
        worker.progress.connect(
            lambda value: self.lbl_status_msg.setText(
                f"Building preview----- {value:.0f}%"))
        worker.done.connect(self._preview_render_done)
        worker.failed.connect(self._preview_render_failed)
        worker.finished.connect(worker.deleteLater)
        self._preview_worker = worker
        worker.start()

    def _needs_composite_preview(self):
        if float(self.project.settings.get("crossfade", 0.0) or 0.0) > 0.01:
            return True
        for clip in self.timeline.clips:
            if clip.track in (1, 3):
                return True
            if clip.effects:
                return True
            if clip.transition and clip.transition > 0.01:
                return True
            if (abs(clip.scale - 1.0) > 0.001
                    or abs(clip.rotation) > 0.001
                    or abs(clip.position_x) > 0.001
                    or abs(clip.position_y) > 0.001
                    or abs(clip.opacity - 1.0) > 0.001):
                return True
        return False

    def _preview_render_done(self, path):
        self._preview_worker = None
        if self._preview_video and os.path.exists(self._preview_video):
            try:
                os.remove(self._preview_video)
            except OSError:
                pass
        self._preview_video = path
        self._preview_fingerprint = self._timeline_fingerprint()
        self._preview_dirty = False
        # Extract preview audio once so Windows can play it directly,
        # bypassing the embedded mpv/Qt audio device entirely.
        try:
            wav = os.path.join(tempfile.gettempdir(),
                               "assemble_preview_audio.wav")
            subprocess.run(
                [tool_path("ffmpeg"), "-hide_banner", "-loglevel", "error",
                 "-y", "-i", path, "-t", "120", "-vn",
                 "-acodec", "pcm_s16le",
                 "-ar", "48000", "-ac", "2", wav],
                capture_output=True, timeout=120,
                creationflags=(subprocess.CREATE_NO_WINDOW
                               if os.name == "nt" else 0))
            if os.path.exists(wav) and os.path.getsize(wav) > 44:
                self._preview_audio_wav = wav
        except Exception:
            self._preview_audio_wav = None
        self._frame_cache.clear()
        self.btn_composite.setEnabled(True)
        self.btn_composite.setText("Composite Preview")
        self.lbl_status_msg.setText("Composite preview ready")
        self.refresh_preview()
        if self._play_after_preview:
            self._play_after_preview = False
            QTimer.singleShot(0, self.toggle_playback)

    def _preview_render_failed(self, message):
        self._preview_worker = None
        self._play_after_preview = False
        self.btn_composite.setEnabled(True)
        self.btn_composite.setText("Composite Preview")
        self.lbl_status_msg.setText("Preview build failed")
        QMessageBox.critical(self, "Preview render", message)

    def _update_history_buttons(self):
        if hasattr(self, "btn_undo"):
            self.btn_undo.setEnabled(self.undo_stack.can_undo())
            self.btn_redo.setEnabled(self.undo_stack.can_redo())

    def autosave(self):
        if not self.project.settings.get("autosave_enabled", True):
            return
        if self._dirty and self.project_path and self.timeline.clips:
            try:
                self._autosave_count += 1
                save_timeline(
                    self.timeline, self.project_path,
                    create_version=self._autosave_count % 30 == 0)
                try:
                    RecoveryJournal(self.project_path).write(
                        self.timeline.to_dict())
                except Exception:
                    pass
                self._dirty = False
                self.lbl_save_state.setText("Saved")
                self._autosave_failures = 0
            except Exception as exc:
                self._autosave_failures += 1
                logging.getLogger(__name__).exception("Autosave failed")
                if self._autosave_failures in (1, 10, 30):
                    self.lbl_status_msg.setText(
                        f"Autosave failed ({self._autosave_failures}): "
                        f"{type(exc).__name__}")

    def restore_autosave(self):
        if not self.project_path:
            return
        candidates = recovery_candidates(self.project_path)
        if not candidates:
            snapshot = RecoveryJournal(self.project_path).latest()
            if not snapshot:
                QMessageBox.information(self, "Restore", "No autosave found.")
                return
            answer = QMessageBox.question(
                self, "Restore recovery",
                "A crash-recovery snapshot was found. Restore it?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if answer != QMessageBox.Yes:
                return
            try:
                timeline = Timeline.from_dict(snapshot)
            except Exception as exc:
                QMessageBox.critical(self, "Restore", str(exc))
                return
            self._apply_recovered_timeline(timeline)
            return
        labels = [
            f"{item['label']}  -  "
            f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(item['mtime']))}"
            for item in candidates
        ]
        chosen, ok = QInputDialog.getItem(
            self, "Restore autosave", "Recovery point:", labels, 0, False)
        if not ok:
            return
        item = candidates[labels.index(chosen)]
        try:
            timeline = load_timeline_file(item["path"])
        except Exception as exc:
            QMessageBox.critical(self, "Restore", str(exc))
            return
        self._apply_recovered_timeline(timeline)

    def _apply_recovered_timeline(self, timeline):
        self.timeline = timeline
        self._dirty = False
        self.canvas.set_timeline(timeline)
        self._segments_fingerprint = None
        self.refresh_preview()
        self.lbl_status_msg.setText("Autosave restored")

    def add_caption(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "Add caption", "Caption text:", "")
        if not ok or not text.strip():
            return
        clip = TimelineClip(
            source_path="", start=self.canvas.playhead, duration=3.0,
            track=3, name="Caption", media_type="caption", role="caption",
            text=text.strip())
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.refresh_caption_list()

    def add_title(self):
        dialog = TitleDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        text, style, duration = dialog.values()
        if not text:
            return
        clip = TimelineClip(
            source_path="", start=self.canvas.playhead, duration=duration,
            track=3, name="Title", media_type="caption", role="caption",
            text=text, effects={"title_style": style})
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.refresh_caption_list()
        self.lbl_status_msg.setText("Title added")

    def refresh_caption_list(self):
        if not hasattr(self, "caption_list"):
            return
        try:
            from shiboken6 import isValid
            if not isValid(self.caption_list):
                return
        except Exception:
            pass
        self.caption_list.blockSignals(True)
        self.caption_list.clear()
        captions = sorted(
            (clip for clip in self.timeline.clips if clip.role == "caption"),
            key=lambda clip: clip.start)
        for clip in captions:
            item = QListWidgetItem(
                f"{self._format(clip.start)}  {clip.text[:60]}")
            item.setData(Qt.UserRole, clip.id)
            self.caption_list.addItem(item)
        self.caption_list.blockSignals(False)

    def seek_caption(self, item):
        if item is None:
            return
        clip = self.timeline.find(item.data(Qt.UserRole))
        if clip is None:
            return
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.playhead = clip.start
        self.on_playhead(clip.start)
        self.canvas.update()

    def edit_caption_from_list(self, item):
        self.seek_caption(item)
        self.edit_caption()
        self.refresh_caption_list()

    def edit_selected_caption(self):
        item = self.caption_list.currentItem()
        if item is not None:
            self.edit_caption_from_list(item)

    def delete_selected_caption(self):
        item = self.caption_list.currentItem()
        if item is None:
            return
        clip_id = item.data(Qt.UserRole)
        before = copy.deepcopy(self.timeline.clips)
        self.timeline.clips = [
            clip for clip in self.timeline.clips if clip.id != clip_id]
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Delete caption"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.refresh_caption_list()

    def add_audio(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Add audio", "", "Audio (*.wav *.mp3 *.m4a *.flac *.ogg)")
        if not path:
            return
        self.media_bin.add_media(path)
        try:
            duration = float(probe(path).get("duration", 0.0) or 3.0)
        except Exception:
            duration = 3.0
        clip = TimelineClip(
            source_path=path, start=self.timeline.duration,
            duration=max(0.2, duration), track=2, name=os.path.basename(path),
            media_type="audio", role="audio", linked_audio=path)
        self.undo_stack.do(AddClip(clip), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.selected_id = clip.id
        self.canvas.selected_id = clip.id
        self.canvas.selected_ids = {clip.id}
        self._load_timeline_thumbnails()

    # -- M1 library workspaces -------------------------------------------
    def _set_media_view_mode(self, mode):
        self.media_bin.set_view_mode(mode)
        self.btn_media_grid.setChecked(mode == "grid")
        self.btn_media_list.setChecked(mode == "list")

    def _build_library_panel(self, label, kind, hint):
        from core.editor.library_presets import presets_for
        from ui.components.library_panel import LibraryPanel
        panel = LibraryPanel(label, presets_for(kind), hint=hint,
                             parent=self, theme=self.theme_name)
        panel.presetActivated.connect(
            lambda preset: self.apply_library_preset(preset))
        if kind == "transition":
            row = QHBoxLayout()
            row.addWidget(QLabel("Duration"))
            self.transition_duration_slider = QSlider(Qt.Horizontal)
            self.transition_duration_slider.setAccessibleName(
                "Transition duration")
            self.transition_duration_slider.setRange(5, 200)
            self.transition_duration_slider.setValue(40)
            self.transition_duration_spin = QDoubleSpinBox()
            self.transition_duration_spin.setAccessibleName(
                "Transition duration seconds")
            self.transition_duration_spin.setRange(0.05, 2.0)
            self.transition_duration_spin.setSingleStep(0.05)
            self.transition_duration_spin.setDecimals(2)
            self.transition_duration_spin.setSuffix(" s")
            self.transition_duration_spin.setMinimumWidth(112)
            self.transition_duration_spin.setMinimumHeight(34)
            self.transition_duration_spin.setValue(0.40)
            self.transition_duration_slider.valueChanged.connect(
                lambda value: self.transition_duration_spin.setValue(
                    value / 100.0))
            self.transition_duration_spin.valueChanged.connect(
                lambda value: self.transition_duration_slider.setValue(
                    int(round(value * 100))))
            row.addWidget(self.transition_duration_slider, 1)
            row.addWidget(self.transition_duration_spin)
            panel.footer.addLayout(row)
            panel.presetSelected.connect(
                lambda preset: self.transition_duration_spin.setValue(
                    max(0.05, float(preset.params.get("duration")
                                    or 0.4))))
            panel.set_extra_payload(lambda: {
                "duration": self.transition_duration_spin.value()})
        elif kind == "title":
            self.title_text_edit = QLineEdit()
            self.title_text_edit.setAccessibleName("Title text")
            self.title_text_edit.setPlaceholderText("Title text")
            panel.footer.addWidget(self.title_text_edit)
            row = QHBoxLayout()
            row.addWidget(QLabel("Duration"))
            self.title_duration_spin = QDoubleSpinBox()
            self.title_duration_spin.setAccessibleName(
                "Title duration seconds")
            self.title_duration_spin.setRange(0.5, 15.0)
            self.title_duration_spin.setSingleStep(0.5)
            self.title_duration_spin.setSuffix(" s")
            self.title_duration_spin.setMinimumWidth(112)
            self.title_duration_spin.setMinimumHeight(34)
            self.title_duration_spin.setValue(3.0)
            row.addWidget(self.title_duration_spin)
            row.addStretch()
            panel.footer.addLayout(row)

            def _title_selected(preset):
                self.title_text_edit.setText(
                    str(preset.params.get("text", "")))
                self.title_duration_spin.setValue(
                    float(preset.params.get("duration", 3.0)))
            panel.presetSelected.connect(_title_selected)
            panel.set_extra_payload(lambda: {
                "text": self.title_text_edit.text(),
                "duration": self.title_duration_spin.value()})
            current = panel.current_preset()
            if current is not None:
                _title_selected(current)
        elif kind == "caption":
            note = QLabel(
                "Karaoke, pop, boxed, minimal and bold-outline are "
                "all honored in export (ASS).")
            note.setObjectName("assembleHint")
            note.setWordWrap(True)
            panel.footer.addWidget(note)
            active = str((self.project.settings.get("caption_style")
                          or {}).get("preset", ""))
            if active:
                panel.set_active(active)
                panel.select_preset(active)
        elif kind == "effect":
            note = QLabel(
                "Effects are stored on the clip and rendered with "
                "ffmpeg filters in export.")
            note.setObjectName("assembleHint")
            note.setWordWrap(True)
            panel.footer.addWidget(note)
        elif kind == "audio":
            row = QHBoxLayout()
            preview_btn = QPushButton("Preview")
            preview_btn.setAccessibleName("Preview selected audio")
            preview_btn.setToolTip("Play the selected bundled audio")
            preview_btn.clicked.connect(
                lambda: self._preview_library_audio(
                    panel.current_preset()))
            row.addWidget(preview_btn)
            row.addStretch()
            panel.footer.addLayout(row)
            panel.set_extra_payload(lambda: {})
        return panel

    def _preview_library_audio(self, preset):
        if preset is None or not preset.params.get("path"):
            self.lbl_status_msg.setText(
                "Choose a bundled audio file to preview, or Apply "
                "\"Add Your BGM File\" to pick your own.")
            return
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            if getattr(self, "_library_audio_player", None) is None:
                self._library_audio_player = QMediaPlayer(self)
                self._library_audio_output = QAudioOutput(self)
                self._library_audio_output.setVolume(0.8)
                self._library_audio_player.setAudioOutput(
                    self._library_audio_output)
            self._library_audio_player.setSource(
                QUrl.fromLocalFile(str(preset.params["path"])))
            self._library_audio_player.play()
            self.lbl_status_msg.setText(f"Previewing {preset.name}")
        except Exception as exc:
            self.lbl_status_msg.setText(f"Audio preview failed: {exc}")

    def on_library_dropped(self, payload_json, start, track):
        try:
            payload = json.loads(payload_json)
        except (TypeError, ValueError):
            return
        from core.editor.library_presets import find_preset
        preset = find_preset(str(payload.get("id", "")))
        if preset is None:
            self.lbl_status_msg.setText(
                f"Unknown library preset: {payload.get('id')}")
            return
        self.apply_library_preset(preset, at_time=float(start),
                                  track=int(track), payload=payload)

    def apply_library_preset(self, preset, at_time=None, track=None,
                             payload=None):
        """Apply a library card: click-apply (playhead/selection) or
        drag-drop (at_time/track from the canvas). Undoable where the
        timeline changes."""
        from core.editor import library_presets as lib
        payload = payload or {}
        playhead = float(self.canvas.playhead)
        if preset.kind == "transition":
            duration = payload.get("duration")
            if duration is None and hasattr(
                    self, "transition_duration_spin"):
                duration = self.transition_duration_spin.value()
            before = copy.deepcopy(self.timeline.clips)
            clip = lib.apply_transition(
                self.timeline, preset, duration=duration,
                at_time=at_time,
                selected_id=(None if at_time is not None
                             else self.selected_id))
            if clip is None:
                self.lbl_status_msg.setText(
                    "Add at least two video clips to use a transition.")
                return
            after = copy.deepcopy(self.timeline.clips)
            self.undo_stack.do(ReplaceTimeline(
                before, after, f"Transition {preset.name}"),
                self.timeline)
            self.selected_id = clip.id
            self.canvas.selected_id = clip.id
            self.canvas.selected_ids = {clip.id}
            message = (f"{preset.name} transition "
                       f"({clip.transition:.2f}s) before {clip.name}")
        elif preset.kind == "title":
            text = payload.get("text")
            if text is None and hasattr(self, "title_text_edit"):
                text = self.title_text_edit.text()
            duration = payload.get("duration")
            if duration is None and hasattr(
                    self, "title_duration_spin"):
                duration = self.title_duration_spin.value()
            clip = lib.create_title_clip(
                preset, playhead if at_time is None else at_time,
                text=text or None, duration=duration, colors=PAINT)
            if not clip.text:
                self.lbl_status_msg.setText("Enter title text first.")
                return
            self.undo_stack.do(AddClip(clip), self.timeline)
            self.selected_id = clip.id
            self.canvas.selected_id = clip.id
            self.canvas.selected_ids = {clip.id}
            message = f"{preset.name} added at {clip.start:.2f}s"
        elif preset.kind == "caption":
            lib.apply_caption_style(
                self.project.settings, preset, colors=PAINT)
            panel = getattr(self, "library_panels", {}).get("caption")
            if panel is not None:
                panel.set_active(preset.id)
            self.timelineApplied.emit()
            message = f"Caption style: {preset.name} (export-real)"
        elif preset.kind == "effect":
            clip = None
            if at_time is not None:
                clip = lib.clip_at(self.timeline, at_time, track)
            if clip is None and self.selected_id:
                candidate = self.timeline.find(self.selected_id)
                if (candidate is not None
                        and candidate.role == "video"
                        and candidate.track in (0, 1)):
                    clip = candidate
            if clip is None:
                clip = lib.clip_at(self.timeline, playhead)
            if clip is None:
                self.lbl_status_msg.setText(
                    "Select a video clip first, then apply the effect.")
                return
            before = copy.deepcopy(self.timeline.clips)
            lib.apply_effect(clip, preset)
            after = copy.deepcopy(self.timeline.clips)
            self.undo_stack.do(ReplaceTimeline(
                before, after, f"Effect {preset.name}"), self.timeline)
            self.selected_id = clip.id
            self.canvas.selected_id = clip.id
            self.canvas.selected_ids = {clip.id}
            message = f"{preset.name} applied to {clip.name}"
        elif preset.kind == "audio":
            path = str(preset.params.get("path") or "")
            if not path:
                path, _ = QFileDialog.getOpenFileName(
                    self, "Add your BGM file", "",
                    "Audio (*.wav *.mp3 *.m4a *.flac *.ogg)")
                if not path:
                    self.lbl_status_msg.setText("No BGM file chosen.")
                    return
            if not os.path.exists(path):
                self.lbl_status_msg.setText(
                    f"Audio file not found: {path}")
                return
            try:
                duration = float(probe(path).get("duration", 0.0) or 3.0)
            except Exception:
                duration = 3.0
            clip = lib.create_audio_clip(
                preset, playhead if at_time is None else at_time,
                duration, path=path)
            self.undo_stack.do(AddClip(clip), self.timeline)
            self.selected_id = clip.id
            self.canvas.selected_id = clip.id
            self.canvas.selected_ids = {clip.id}
            message = (f"{preset.name} added at {clip.start:.2f}s"
                       + (" (ducked under narration)"
                          if clip.duck else ""))
        else:
            return
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(message)

    def apply_asset_from_workspace(self, asset):
        """Apply a persistent-asset-tab item at the playhead."""
        from core.assets.application import apply_asset
        before = copy.deepcopy(self.timeline.clips)
        working = copy.deepcopy(self.timeline)
        try:
            message = apply_asset(
                working, asset, at=float(self.canvas.playhead))
        except Exception as exc:
            self.lbl_status_msg.setText(f"Asset failed: {exc}")
            return
        self.undo_stack.do(
            ReplaceTimeline(before, working.clips,
                            f"Add {asset.name}"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(message)

    def open_asset_library(self):
        """Open the local asset pack browser and apply the selected item."""
        from core.assets.application import apply_asset
        from core.assets.registry import AssetRegistry
        from ui.components.asset_browser import AssetBrowserDialog
        dialog = AssetBrowserDialog(AssetRegistry(), self)
        if dialog.exec() != AssetBrowserDialog.Accepted:
            return
        asset, params = dialog.selected()
        if asset is None:
            return
        before = copy.deepcopy(self.timeline.clips)
        working = copy.deepcopy(self.timeline)
        try:
            message = apply_asset(
                working, asset, at=float(self.canvas.playhead), params=params)
        except Exception as exc:
            self.lbl_status_msg.setText(f"Asset failed: {exc}")
            return
        self.undo_stack.do(
            ReplaceTimeline(before, working.clips,
                            f"Add {asset.name}"), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(message)

    def run_auto_edit(self):
        """Start the AI Auto Edit worker without blocking the editor."""
        if not self.timeline.clips:
            self.lbl_status_msg.setText("Add clips before Auto Edit.")
            return
        worker = getattr(self, "_auto_edit_worker", None)
        if worker is not None and worker.isRunning():
            return
        self._auto_edit_before = copy.deepcopy(self.timeline.clips)
        worker = AutoEditWorker(
            self.project, self.timeline, self.project_path, self)
        worker.progress.connect(self.lbl_status_msg.setText)
        worker.progress.connect(self._auto_edit_progress_text)
        worker.done.connect(self._auto_edit_done)
        worker.failed.connect(self._auto_edit_failed)
        worker.cancelled.connect(self._auto_edit_cancelled)
        self._auto_edit_worker = worker
        self._auto_edit_progress_dialog = QProgressDialog(
            "Auto Edit: starting...", "Cancel", 0, 0, self)
        self._auto_edit_progress_dialog.setWindowTitle("Auto Edit")
        self._auto_edit_progress_dialog.canceled.connect(worker.cancel)
        self._auto_edit_progress_dialog.setWindowModality(Qt.NonModal)
        self._auto_edit_progress_dialog.setMinimumDuration(0)
        self._auto_edit_progress_dialog.show()
        if hasattr(self, "btn_auto_edit"):
            self.btn_auto_edit.setEnabled(False)
        self.lbl_status_msg.setText("AI Auto Edit: starting...")
        worker.start()

    def _auto_edit_progress_text(self, message):
        dialog = getattr(self, "_auto_edit_progress_dialog", None)
        if dialog is not None:
            dialog.setLabelText(message)

    def _auto_edit_cleanup(self):
        self._auto_edit_worker = None
        dialog = getattr(self, "_auto_edit_progress_dialog", None)
        if dialog is not None:
            dialog.close()
            self._auto_edit_progress_dialog = None
        if hasattr(self, "btn_auto_edit"):
            self.btn_auto_edit.setEnabled(True)

    def _auto_edit_cancelled(self):
        self._auto_edit_cleanup()
        self.lbl_status_msg.setText("Auto Edit cancelled; nothing changed")

    def _auto_edit_done(self, polished, plan):
        self._auto_edit_cleanup()
        if polished is None or plan is None or not plan.ops:
            self.run_classic_auto_edit()
            self.lbl_status_msg.setText(
                "Auto Edit made no safe change; used Classic Auto Edit")
            return
        # Fresh plan, fresh review: show ops grouped by editing skill
        # plus the transition grammar chosen per boundary.
        dialog = QDialog(self)
        dialog.setWindowTitle("Auto Edit plan")
        dialog.resize(680, 520)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(plan.summary()))
        lines = []
        for skill, ops in plan.grouped().items():
            lines.append(f"{skill} ({len(ops)})")
            for op in ops[:12]:
                lines.append(f"  - {op.action}: {op.reason}")
        if plan.transitions:
            lines.append("")
            lines.append("Transitions: " + " -> ".join(
                str(t.get("style", "cut")) for t in plan.transitions))
        text = QPlainTextEdit("\n".join(lines))
        text.setReadOnly(True)
        layout.addWidget(text, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Apply edit")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            self.lbl_status_msg.setText(
                "Auto Edit plan discarded; nothing changed")
            return
        self.undo_stack.do(
            ReplaceTimeline(
                self._auto_edit_before, polished.clips, "Auto Edit"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Auto Edit applied: {plan.summary()} (one undo step)")

    def _auto_edit_failed(self, message):
        self._auto_edit_worker = None
        dialog = getattr(self, "_auto_edit_progress_dialog", None)
        if dialog is not None:
            dialog.close()
            self._auto_edit_progress_dialog = None
        if hasattr(self, "btn_auto_edit"):
            self.btn_auto_edit.setEnabled(True)
        self.run_classic_auto_edit()
        self.lbl_status_msg.setText(
            f"AI Auto Edit failed ({message}); used Classic Auto Edit")

    def run_classic_auto_edit(self):
        if not self.timeline.clips:
            self.lbl_status_msg.setText("Add clips before Auto Edit.")
            return
        before = copy.deepcopy(self.timeline.clips)
        from core.agent.autopilot import auto_edit, quality_score
        updated = auto_edit(self.timeline, self.project)
        self.undo_stack.do(
            ReplaceTimeline(before, updated.clips, "Classic Auto Edit"),
            self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self._refresh_inspector()
        self.refresh_preview()
        self.lbl_status_msg.setText(
            f"Classic Auto Edit {quality_score(self.timeline):.1f}/10: "
            "gaps closed, J-cut narration, hook, captions and transitions")

    def split_clip(self):
        at = max(0.0, self.canvas.playhead)
        selected = (self.timeline.find(self.selected_id)
                    if self.selected_id is not None else None)
        if (selected is not None
                and selected.start + 0.04 < at < selected.end - 0.04):
            targets = [selected]
        else:
            targets = [
                clip for clip in self.timeline.clips
                if clip.start + 0.04 < at < clip.end - 0.04
                and clip.track not in self.timeline.locked_tracks]
        if not targets:
            self.lbl_status_msg.setText(
                "Place the playhead inside a clip, then cut.")
            return
        for clip in targets:
            self.undo_stack.do(SplitClip(clip.id, at), self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(
            f"Cut {len(targets)} clip(s) at {at:.2f}s")

    def delete_selected(self):
        ids = set(self.canvas.selected_ids)
        if not ids and self.selected_id is not None:
            ids = {self.selected_id}
        if not ids:
            return
        before = copy.deepcopy(self.timeline.clips)
        self.timeline.clips = [
            clip for clip in self.timeline.clips if clip.id not in ids]
        after = copy.deepcopy(self.timeline.clips)
        self.undo_stack.do(
            ReplaceTimeline(before, after, "Delete clips"), self.timeline)
        self._touch()
        self.selected_id = None
        self.canvas.selected_id = None
        self.canvas.selected_ids.clear()
        self.canvas.set_timeline(self.timeline)
        self.lbl_status_msg.setText(f"Deleted {len(ids)} clip(s)")
        self._refresh_inspector()

    def delete_clip(self):
        if len(getattr(self.canvas, "selected_ids", set())) > 1:
            self.delete_selected()
            return
        if self.selected_id is None:
            return
        self.undo_stack.do(DeleteClip(self.selected_id), self.timeline)
        self._touch()
        self.selected_id = None
        self.canvas.selected_id = None
        self.canvas.selected_ids.clear()
        self.canvas.set_timeline(self.timeline)

    def ripple_delete(self):
        ids = set(self.canvas.selected_ids)
        if not ids and self.selected_id is not None:
            ids = {self.selected_id}
        if not ids:
            return
        if len(ids) == 1:
            self.undo_stack.do(
                RippleDeleteClip(next(iter(ids))), self.timeline)
        else:
            self.undo_stack.do(RippleDeleteClips(sorted(ids)), self.timeline)
        self.canvas.selected_ids.clear()
        self._touch()
        self.selected_id = None
        self.canvas.selected_id = None
        self.canvas.set_timeline(self.timeline)

    def undo(self):
        self.undo_stack.undo(self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def redo(self):
        self.undo_stack.redo(self.timeline)
        self._touch()
        self.canvas.set_timeline(self.timeline)

    def _bind_project_segments(self, timeline):
        by_name = {
            f"Scene {segment.id}": segment
            for segment in getattr(self.project, "segments", []) or []
        }
        for clip in timeline.clips:
            if (getattr(clip, "role", "video") == "video"
                    and clip.name in by_name):
                clip.original_segment = by_name[clip.name]

    def sync_to_project(self):
        """Write the canonical timeline into the project without losing tracks."""
        if self.project is None:
            return
        from core.editor.session import EditSession
        self._store_active_sequence()
        applied = self.timeline
        if any(clip.media_type == "sequence" for clip in self.timeline.clips):
            from core.editor.render import flatten_sequences
            applied = flatten_sequences(self.timeline, self.sequence_map())
        self._bind_project_segments(applied)
        session = EditSession(
            self.project, self.timeline, self.project_path,
            sequences=self.sequence_store,
            active_sequence=self.active_sequence_id)
        session.sync_to_project(applied.to_segments())
        self.sequence_store = session.sequences
        self._canonical_fingerprint = repr(self.timeline.to_dict().get("clips"))
        self._segments_fingerprint = self._fingerprint(self.project.segments)

    def apply_edits(self):
        if self.project is not None:
            self.sync_to_project()
            if self.project_path:
                clear_autosave(self.project_path)
            self._dirty = False
            self.lbl_save_state.setText("Saved")
            self.timelineApplied.emit()
            QMessageBox.information(self, "Timeline", "Edits applied to the project.")

    def export_video(self):
        if self.project is None or not self.timeline.clips:
            QMessageBox.information(self, "Export", "Add at least one clip first.")
            return
        if self._render_worker is not None:
            return
        if self.project_path:
            base = os.path.splitext(os.path.basename(self.project_path))[0]
            default_output = os.path.join(
                os.path.dirname(self.project_path), base + "_export.mp4")
        else:
            default_output = os.path.abspath("out_editor.mp4")
        before_settings = copy.deepcopy(self.project.settings)
        try:
            from core.editor.presets import load_library
            shared = load_library(fallback=self._preset_fallback_path())
        except Exception:
            shared = {}
        dialog = ExportDialog(
            self.project.settings, default_output, self,
            presets={**shared,
                     **self.project.settings.get("export_presets", {})},
            duration=self.timeline.duration)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            from core.editor.presets import merge_into_library
            merged, _saved = merge_into_library(
                dialog.presets, dialog.deleted_presets,
                fallback=self._preset_fallback_path())
            self.project.settings["export_presets"] = merged
        except Exception:
            self.project.settings["export_presets"] = dialog.presets
        self._store_active_sequence()
        self.record_settings_history(
            "Export presets", before_settings)
        self._start_preset_sync_watch()
        output = dialog.output_path()
        if not output:
            return
        settings = dict(self.project.settings)
        settings.update(dialog.values())
        start = float(settings.pop("range_start", 0.0) or 0.0)
        end = float(settings.pop("range_end", self.timeline.duration))
        include_captions = bool(settings.pop("include_captions", True))
        timeline = self.timeline
        if (start > 0.0 or end < self.timeline.duration
                or not include_captions):
            timeline = self.timeline.slice_range(
                start, end, include_captions=include_captions)
            if not timeline.clips:
                QMessageBox.information(
                    self, "Export", "The selected range has no clips.")
                return
        self._export_queue = []
        self._batch_retry_limit = 0
        self._batch_retry_index = 0
        self._batch_continue = False
        self._start_render(output, settings, timeline)

    def export_sequences_parallel(self):
        if getattr(self, "_parallel_worker", None) is not None:
            return
        self._store_active_sequence()
        folder = QFileDialog.getExistingDirectory(
            self, "Export sequences in parallel to folder")
        if not folder:
            return
        jobs = []
        for sequence_id, data in self.sequence_store.items():
            timeline = Timeline.from_dict(data.get("timeline", {}))
            if not timeline.clips:
                continue
            name = data.get("name", sequence_id)
            safe = "".join(
                ch if ch.isalnum() or ch in " -_" else "_" for ch in name)
            jobs.append((
                os.path.join(folder, f"{safe.strip() or sequence_id}.mp4"),
                dict(data.get("settings", {})), timeline))
        if not jobs:
            QMessageBox.information(
                self, "Parallel export", "No non-empty sequences.")
            return
        worker = ParallelRenderWorker(jobs, 2, self)
        worker.progress.connect(self._parallel_progress)
        worker.finished_ok.connect(self._parallel_done)
        worker.failed.connect(self._parallel_failed)
        worker.finished.connect(self._parallel_finished)
        self._parallel_worker = worker
        self.lbl_status_msg.setText(
            f"Parallel export: {len(jobs)} sequence(s)")
        worker.start()

    def _parallel_progress(self, done, total, output):
        self.lbl_status_msg.setText(
            f"Parallel export {done}/{total}: {os.path.basename(output)}")

    def _parallel_done(self, ok, total):
        self.lbl_status_msg.setText(
            f"Parallel export complete: {ok}/{total}")

    def _parallel_failed(self, message):
        self.lbl_status_msg.setText(f"Parallel export errors: {message}")

    def _parallel_finished(self):
        worker = getattr(self, "_parallel_worker", None)
        self._parallel_worker = None
        if worker is not None:
            worker.deleteLater()

    def export_all_sequences(self):
        if self._render_worker is not None:
            return
        self._store_active_sequence()
        folder = QFileDialog.getExistingDirectory(
            self, "Export all sequences to folder")
        if not folder:
            return
        jobs = []
        for sequence_id, data in self.sequence_store.items():
            timeline = Timeline.from_dict(data.get("timeline", {}))
            if not timeline.clips:
                continue
            name = data.get("name", sequence_id)
            safe = "".join(
                ch if ch.isalnum() or ch in " -_" else "_" for ch in name)
            jobs.append((
                os.path.join(folder, f"{safe.strip() or sequence_id}.mp4"),
                dict(data.get("settings", {})), timeline))
        if not jobs:
            QMessageBox.information(
                self, "Export all sequences", "No non-empty sequences.")
            return
        self._sequence_jobs = jobs[1:]
        self._start_render(*jobs[0])

    def batch_export(self):
        if self.project is None or not self.timeline.clips:
            QMessageBox.information(self, "Batch export", "Add a clip first.")
            return
        if self._render_worker is not None:
            return
        if self.project_path:
            default_dir = os.path.dirname(self.project_path)
        else:
            default_dir = os.getcwd()
        dialog = BatchExportDialog(self.project.settings, default_dir, self)
        if dialog.exec() != QDialog.Accepted:
            return
        jobs = dialog.jobs()
        if not jobs:
            QMessageBox.information(
                self, "Batch export", "Select at least one resolution.")
            return
        self._export_queue = jobs
        self._batch_retry_limit = dialog.retry_count()
        self._batch_retry_index = 0
        self._batch_continue = dialog.continue_on_failure()
        if self.project_path:
            try:
                save_export_queue(self.project_path, jobs)
            except OSError:
                pass
        self._start_render(*jobs[0])

    def share_review_link(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Review link", "Save the project first.")
            return
        try:
            folder = tempfile.mkdtemp(prefix="aas_review_link_")
            archive = self.write_review_package(folder, "Shared review link")
            served = tempfile.mkdtemp(prefix="aas_review_serve_")
            with zipfile.ZipFile(archive) as handle:
                handle.extractall(served)
            allow_lan = QMessageBox.question(
                self, "Review link scope",
                "Should reviewers on your local network be able to open "
                "this link?\n\n"
                "Only enable this on a trusted network. Anyone with the "
                "link can view the review package; there is no encryption.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            from core.review_link import ReviewLinkServer
            if getattr(self, "_review_link_server", None) is not None:
                self._review_link_server.stop()
            server = ReviewLinkServer(
                served, host="0.0.0.0" if allow_lan == QMessageBox.Yes
                else "127.0.0.1")
            url = server.start()
            self._review_link_server = server
            QApplication.clipboard().setText(url)
            QMessageBox.information(
                self, "Review link",
                "Local review link copied to the clipboard:\n\n"
                f"{url}\n\nThe link is read-only and works while the app "
                "is open.")
        except Exception as exc:
            QMessageBox.warning(self, "Review link", str(exc))

    def export_review_package(self):
        base = (os.path.dirname(self.project_path)
                if self.project_path else os.getcwd())
        folder = QFileDialog.getExistingDirectory(
            self, "Choose review package folder", base)
        if not folder:
            return
        notes, ok = QInputDialog.getMultiLineText(
            self, "Review notes", "Notes for reviewers:", "")
        if not ok:
            return
        try:
            archive = self.write_review_package(folder, notes)
        except OSError as exc:
            QMessageBox.warning(self, "Review package", str(exc))
            return
        self.lbl_status_msg.setText(f"Review package: {archive}")
        QMessageBox.information(
            self, "Review package",
            f"Created:\n{archive}\n\nShare the ZIP with reviewers.")

    def write_review_package(self, folder, notes=""):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        destination = os.path.join(folder, f"review_{stamp}")
        os.makedirs(destination, exist_ok=True)
        if self.project_path and os.path.exists(self.project_path):
            shutil.copy2(
                self.project_path,
                os.path.join(destination, "project.json"))
        timeline = self.timeline.to_dict()
        with open(os.path.join(destination, "timeline.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(timeline, handle, indent=2)
        review_rows = []
        approvals = []
        versions = []
        if self.project_path:
            from core.editor.review import ReviewStore
            from core.editor.versions import VersionStore
            store = ReviewStore(self.project_path)
            review_rows = store.comments()
            approvals = store.approvals()
            versions = VersionStore(self.project_path).list()
            review_file = store.path
            if os.path.exists(review_file):
                shutil.copy2(review_file,
                             os.path.join(destination, "review.json"))
        with open(os.path.join(destination, "versions.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(versions, handle, indent=2)
        manifest = {
            "package_version": 1,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "project": self.project.name,
            "duration": self.timeline.duration,
            "clips": len(timeline.get("clips", [])),
            "comments": len(review_rows),
            "approvals": len(approvals),
            "versions": len(versions),
            "notes": notes,
        }
        with open(os.path.join(destination, "manifest.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2)
        comments_html = "".join(
            f"<li>{float(c.get('time', 0)):.2f}s - "
            f"{html.escape(str(c.get('text', '')))} "
            f"({html.escape(str(c.get('author', '')))})</li>"
            for c in review_rows)
        approvals_html = "".join(
            f"<li>{html.escape(str(a.get('version_id', '')))} - "
            f"{html.escape(str(a.get('status', '')))} by "
            f"{html.escape(str(a.get('reviewer', '')))}</li>"
            for a in approvals)
        rows = "".join(
            f"<tr><td>{html.escape(str(c.get('track')))}</td>"
            f"<td>{html.escape(str(c.get('name') or c.get('source_path')))}</td>"
            f"<td>{float(c.get('start', 0)):.2f}s</td>"
            f"<td>{float(c.get('duration', 0)):.2f}s</td>"
            f"<td>{html.escape(str(c.get('role')))}</td></tr>"
            for c in timeline.get("clips", []))
        markers = "".join(
            f"<li>{float(m.get('time', 0)):.2f}s - "
            f"{html.escape(str(m.get('name', '')))}</li>"
            for m in timeline.get("markers", []))
        width = int(self.project.settings.get("width", 1080))
        height = int(self.project.settings.get("height", 1920))
        duration = self.timeline.duration
        page = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Review</title>
<style>body{{font-family:Arial,sans-serif;margin:32px;color:#222}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;
padding:6px;text-align:left}}code{{background:#eee;padding:2px}}</style>
</head><body>
<h1>{html.escape(self.project.name or 'Untitled project')}</h1>
<p><b>{width} x {height}</b> | <b>{duration:.2f}s</b> |
{len(timeline.get('clips', []))} clips</p>
<h2>Reviewer notes</h2><pre>{html.escape(notes or 'No notes')}</pre>
<h2>Markers</h2><ul>{markers or '<li>None</li>'}</ul>
<h2>Comments</h2><ul id="commentList">{comments_html or '<li>None</li>'}</ul>
<h2>Approvals</h2><ul>{approvals_html or '<li>None</li>'}</ul>
<h2>Timeline</h2><table><tr><th>Track</th><th>Clip</th>
<th>Start</th><th>Duration</th><th>Role</th></tr>{rows}</table>
<h2>Add review comment</h2>
<form id="commentForm">
<input id="commentTime" type="number" step="0.1" min="0" value="0"
       style="width:80px" title="Time in seconds">
<input id="commentText" placeholder="Comment" style="width:60%">
<button type="submit">Add</button></form>
<p id="commentStatus"></p>
<script>
document.getElementById('commentForm').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const text = document.getElementById('commentText').value.trim();
  if (!text) return;
  const response = await fetch('api/comments', {{
    method: 'POST', headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      time: Number(document.getElementById('commentTime').value || 0),
      text: text}})
  }});
  document.getElementById('commentStatus').textContent =
    response.ok ? 'Comment saved.' : 'Comment failed.';
  if (response.ok) loadComments();
}});
async function loadComments() {{
  try {{
    const response = await fetch('review.json?t=' + Date.now());
    const data = await response.json();
    const list = document.getElementById('commentList');
    const rows = (data.comments || []).map(function (c) {{
      return '<li>' + Number(c.time || 0).toFixed(2) + 's - ' +
        String(c.text || '').replace(/[<>&]/g, '') + ' (' +
        String(c.author || '') + ')</li>';
    }});
    list.innerHTML = rows.length ? rows.join('') : '<li>None</li>';
  }} catch (e) {{}}
}}
loadComments();
setInterval(loadComments, 4000);
</script>
</body></html>"""
        with open(os.path.join(destination, "review.html"),
                  "w", encoding="utf-8") as handle:
            handle.write(page)
        with open(os.path.join(destination, "README.txt"),
                  "w", encoding="utf-8") as handle:
            handle.write(
                "Review package\n"
                "Open review.html for the summary. project.json and "
                "timeline.json are the editable source data. "
                "review.json, versions.json and manifest.json are included "
                "for audit.\n")
        return shutil.make_archive(destination, "zip", destination)

    def open_export_queue(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Export queue",
                "Save the project before using the export queue.")
            return
        jobs = load_export_queue(self.project_path)
        if not jobs:
            QMessageBox.information(
                self, "Export queue", "No queued exports.")
            return
        dialog = ExportQueueDialog(jobs, self)
        if dialog.exec() != QDialog.Accepted:
            return
        jobs = dialog.jobs()
        try:
            save_export_queue(self.project_path, jobs)
        except OSError:
            pass
        if not jobs:
            self._export_queue = []
            self.lbl_status_msg.setText("Export queue cleared")
            return
        self._export_queue = jobs
        self._batch_retry_limit = 0
        self._batch_retry_index = 0
        self._batch_continue = False
        self._start_render(*jobs[0])
        self.lbl_status_msg.setText(
            f"Resuming {len(jobs)} queued export(s)")

    def resume_batch_export(self):
        if not self.project_path:
            return
        jobs = load_export_queue(self.project_path)
        if not jobs:
            QMessageBox.information(
                self, "Batch export", "No pending batch export found.")
            return
        if self._render_worker is not None:
            return
        self._export_queue = jobs
        self._batch_retry_limit = 0
        self._batch_retry_index = 0
        self._batch_continue = False
        self._start_render(*jobs[0])
        self.lbl_status_msg.setText(
            f"Resuming {len(jobs)} queued export(s)")

    def _start_render(self, output, settings, timeline=None):
        self.btn_export.setEnabled(False)
        self.btn_export.setText("Rendering...")
        work_dir = None
        if self.project_path:
            work_dir = os.path.join(
                os.path.dirname(os.path.abspath(self.project_path)),
                ".anime_ai_studio", "render_cache")
        worker = TimelineRenderWorker(
            timeline or self.timeline, output, settings, self,
            work_dir=work_dir, sequence_map=self.sequence_map())
        worker.progress.connect(self._render_progress)
        worker.done.connect(self._render_done)
        worker.failed.connect(self._render_failed)
        worker.cancelled.connect(self._render_cancelled)
        worker.finished.connect(worker.deleteLater)
        self._render_worker = worker
        self.btn_pause_export.setText("Pause")
        self.btn_pause_export.show()
        self.btn_cancel_export.show()
        worker.start()

    def toggle_export_pause(self):
        worker = self._render_worker
        if worker is None:
            return
        if worker.pause_event.is_set():
            worker.resume()
            self.btn_pause_export.setText("Pause")
            self.lbl_status_msg.setText("Export resumed")
        else:
            worker.pause()
            self.btn_pause_export.setText("Resume")
            self.lbl_status_msg.setText(
                "Export paused at the next segment boundary")

    def cancel_export(self):
        worker = self._render_worker
        if worker is None:
            return
        worker.cancel()
        self.btn_cancel_export.setEnabled(False)
        self.lbl_status_msg.setText("Cancelling export...")

    def _render_progress(self, value):
        self.btn_export.setText(f"Rendering {value:.0f}%")

    def _render_cancelled(self):
        telemetry.record("export_cancelled")
        self._render_worker = None
        self._export_queue = []
        self.btn_pause_export.hide()
        self.btn_cancel_export.hide()
        self.btn_cancel_export.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.btn_export.setText("Export")
        self.lbl_status_msg.setText(
            "Export stopped; cached segments retained")
        QMessageBox.information(
            self, "Export",
            "Export stopped.\n\nCompleted clip segments are cached. "
            "Export again to resume.")

    def _render_done(self, path):
        telemetry.record("export_success")
        try:
            from core.trust.disclosure import write_sidecar
            write_sidecar(self.project, path, self.project_path)
        except Exception:
            pass
        try:
            from core.agent.qc import inspect_export
            expected = None if self._sequence_jobs else float(
                self.timeline.duration)
            report = inspect_export(
                path, expected_duration=expected,
                expected_width=int(self.project.settings.get("width", 0) or 0) or None,
                expected_height=int(self.project.settings.get("height", 0) or 0) or None)
            with open(path + ".qc.json", "w", encoding="utf-8") as handle:
                handle.write(__import__("json").dumps(
                    report.as_dict(), ensure_ascii=False, indent=2))
            if not report.ok:
                from core.agent.qc import repair_export
                repaired = repair_export(
                    path, expected_duration=expected,
                    expected_width=int(self.project.settings.get("width", 0) or 0) or None,
                    expected_height=int(self.project.settings.get("height", 0) or 0) or None)
                if repaired.ok:
                    report = repaired
            if not report.ok:
                self._render_worker = None
                self.btn_pause_export.hide()
                self.btn_cancel_export.hide()
                self.btn_cancel_export.setEnabled(True)
                self.btn_export.setEnabled(True)
                self.btn_export.setText("Export")
                self.lbl_status_msg.setText(
                    "Export blocked by QC; review the report and retry")
                QMessageBox.critical(
                    self, "Export QC failed",
                    "Export completed but failed QC. Delivery is blocked.\n\n"
                    + path + ".qc.json")
                return
            self.lbl_status_msg.setText("Export QC passed")
        except Exception as exc:
            self.lbl_status_msg.setText(
                f"Export finished; QC could not run: {exc}")
        self._render_worker = None
        self._batch_retry_index = 0
        if self._sequence_jobs:
            output, settings, timeline = self._sequence_jobs.pop(0)
            self.lbl_status_msg.setText(
                f"Sequence export: {len(self._sequence_jobs)} remaining")
            self._start_render(output, settings, timeline)
            return
        if self._export_queue:
            self._export_queue.pop(0)
            if self._export_queue:
                if self.project_path:
                    try:
                        save_export_queue(
                            self.project_path, self._export_queue)
                    except OSError:
                        pass
                output, settings = self._export_queue[0]
                self.lbl_status_msg.setText(
                    f"Batch: {len(self._export_queue)} job(s) remaining")
                self._start_render(output, settings)
                return
            if self.project_path:
                clear_export_queue(self.project_path)
        self.btn_pause_export.hide()
        self.btn_cancel_export.hide()
        self.btn_cancel_export.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.btn_export.setText("Export")
        if getattr(self, "_review_link_server", None) is not None:
            try:
                self._review_link_server.stop()
            except Exception:
                pass
            self._review_link_server = None
        if self.project_path:
            clear_autosave(self.project_path)
        QMessageBox.information(self, "Export", f"Rendered:\n{path}")

    def _render_failed(self, message):
        telemetry.record("export_failure")
        self._render_worker = None
        if self._export_queue:
            if self._batch_retry_index < self._batch_retry_limit:
                self._batch_retry_index += 1
                output, settings = self._export_queue[0]
                self.lbl_status_msg.setText(
                    f"Retrying job {self._batch_retry_index}/"
                    f"{self._batch_retry_limit}")
                self._start_render(output, settings)
                return
            if self._batch_continue and len(self._export_queue) > 1:
                self._export_queue.pop(0)
                if self.project_path:
                    try:
                        save_export_queue(
                            self.project_path, self._export_queue)
                    except OSError:
                        pass
                output, settings = self._export_queue[0]
                self.lbl_status_msg.setText("Skipped failed job")
                self._start_render(output, settings)
                return
        self._export_queue = []
        self.btn_pause_export.hide()
        self.btn_cancel_export.hide()
        self.btn_cancel_export.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.btn_export.setText("Export")
        QMessageBox.critical(self, "Export failed", message)

    def toggle_audition(self):
        if self.is_playing:
            self._stop_playback()
        if self._sound is not None and self._sound.isPlaying():
            self._stop_audition()
            return
        clip = self.timeline.find(self.selected_id) if self.selected_id else None
        source = None
        if clip is not None:
            source = clip.linked_audio or (
                clip.source_path if clip.role == "audio" else None)
        if not source or not os.path.exists(source):
            QMessageBox.information(
                self, "Audition", "Select an audio clip or a clip with narration.")
            return
        # Always transcode to PCM WAV: some .wav files are actually MP3 data
        # and QSoundEffect refuses to decode them.
        fd, wav = tempfile.mkstemp(suffix=".wav", prefix="assemble_audio_")
        os.close(fd)
        try:
            from core.ffmpeg_utils import run_ffmpeg
            run_ffmpeg(["-i", source, "-ar", "48000", "-ac", "1",
                        "-c:a", "pcm_s16le", "-y", wav])
            self._audition_temp = wav
        except Exception as exc:
            QMessageBox.warning(self, "Audition", str(exc))
            return
        if self._sound is None:
            self._sound = QSoundEffect(self)
            self._sound.playingChanged.connect(self._audition_changed)
        self._sound.setSource(QUrl.fromLocalFile(os.path.abspath(wav)))
        self._sound.setVolume(0.9)
        self._sound.play()
        self.btn_audition.setText("Stop")

    def _audition_changed(self):
        if self._sound is not None and not self._sound.isPlaying():
            self.btn_audition.setText("Audition")
            self._audition_stopped()

    def _audition_stopped(self):
        if self._audition_temp and os.path.exists(self._audition_temp):
            try:
                os.remove(self._audition_temp)
            except OSError:
                pass
        self._audition_temp = None

    def _stop_audition(self):
        if self._sound is not None:
            self._sound.stop()
        self.btn_audition.setText("Audition")
        self._audition_stopped()

    def toggle_playback(self):
        if getattr(self, "_source_mode", False):
            if self._source_timer.isActive():
                self._source_timer.stop()
                self.btn_play.setText("Play")
            elif self._source_path:
                if self._source_time >= self._source_duration - 0.05:
                    self._source_seek(0.0)
                self._source_timer.start()
                self.btn_play.setText("Pause")
            return
        if self.is_playing:
            self._stop_playback()
            return
        self._stop_audition()
        start = self.canvas.playhead
        end = self.timeline.duration
        if end <= start + 0.01:
            start = 0.0
        if end <= 0.05:
            QMessageBox.information(self, "Playback", "Add a clip first.")
            return
        # Never block Play on a full composite render. Play the direct timeline
        # immediately; an existing composite is used when it is already ready.
        if (self._needs_composite_preview()
                and self._preview_video is None):
            self._play_after_preview = False
        if (self._preview_video and not self._preview_dirty
                and os.path.exists(self._preview_video)
                and getattr(self, "mpv_preview", None) is not None
                and self.mpv_preview.play(self._preview_video, start)):
            self._mpv_mode = True
            self.is_playing = True
            self._play_start = start
            self._play_end = end
            self.btn_play.setText("Pause")
            self.btn_play.setEnabled(True)
            self.mpv_preview.show()
            self.mpv_preview.raise_()
            self._play_clock.start()
            self.timer.start()
            if (start < 0.5
                    and getattr(self, "_preview_audio_wav", None)
                    and self._playback_engine.audio.play(
                        self._preview_audio_wav)):
                return
            audio_clips = [clip for clip in self.timeline.clips
                           if clip.role == "audio"]
            if audio_clips and getattr(self, "_mpv_audio_worker", None) is None:
                worker = PreviewAudioWorker(
                    self.timeline, start,
                    min(end, start + 120.0), self)
                worker.ready.connect(self._mpv_audio_ready)
                worker.failed.connect(worker.deleteLater)
                worker.finished.connect(worker.deleteLater)
                self._mpv_audio_worker = worker
                worker.start()
            return
        self._play_start = start
        self._play_end = end
        self._play_requested = True
        has_audio = (2 not in self.timeline.muted_tracks
                     and any(c.role == "audio" for c in self.timeline.clips))
        if not has_audio:
            self._begin_playback(None)
            return
        self.btn_play.setText("Preparing-----")
        self.btn_play.setEnabled(False)
        worker = PreviewAudioWorker(
            self.preview_timeline(), start,
            min(end, start + 120.0), self)
        worker.ready.connect(self._preview_audio_ready)
        worker.failed.connect(self._preview_audio_failed)
        worker.finished.connect(worker.deleteLater)
        self._audio_worker = worker
        worker.start()

    def _preview_audio_ready(self, path):
        self._audio_worker = None
        if not getattr(self, "_play_requested", False):
            try:
                os.remove(path)
            except OSError:
                pass
            return
        self._preview_audio_temp = path
        self._begin_playback(path)

    def _preview_audio_failed(self, _message):
        self._audio_worker = None
        if getattr(self, "_play_requested", False):
            self._begin_playback(None)

    def _begin_playback(self, audio_path, direction=1, rate=1.0):
        self._mpv_mode = False
        if getattr(self, "mpv_preview", None) is not None:
            self.mpv_preview.hide()
        self.timer.stop()
        self._play_direction = 1 if direction >= 0 else -1
        self._play_rate = max(1.0, min(4.0, rate))
        self._play_start = self.canvas.playhead
        self._play_end = (self.timeline.duration
                          if self._play_direction > 0 else 0.0)
        self.btn_play.setEnabled(True)
        self.is_playing = True
        self._dropped_frames = 0
        self._last_playback_tick = None
        self.lbl_monitor.setText("Fit | drops 0")
        self.btn_play.setText("Pause")
        self.canvas.playhead = self._play_start
        self._stream_disabled = False
        self._start_stream()
        self.prefetch_playback()
        if self._preview_sound is not None:
            self._preview_sound.stop()
        if audio_path and self._play_direction > 0 and self._play_rate == 1.0:
            played = self._playback_engine.audio.play(audio_path)
            if not played and not self._start_audio_clock(audio_path):
                if self._preview_sound is None:
                    self._preview_sound = QSoundEffect(self)
                self._preview_sound.setSource(QUrl.fromLocalFile(audio_path))
                self._preview_sound.setVolume(0.9)
                self._preview_sound.play()
        self._play_clock.start()
        self.timer.start()
        self.on_playhead(self._play_start)
        self.lbl_status_msg.setText(
            f"{'Forward' if self._play_direction > 0 else 'Reverse'} "
            f"{self._play_rate:.0f}x")

    def _start_audio_clock(self, path):
        self._stop_audio_clock()
        try:
            import wave
            with wave.open(path, "rb") as source:
                channels = source.getnchannels()
                rate = source.getframerate()
                width = source.getsampwidth()
                frames = source.readframes(source.getnframes())
            if width != 2:
                return False
            fmt = QAudioFormat()
            fmt.setSampleRate(rate)
            fmt.setChannelCount(channels)
            fmt.setSampleFormat(QAudioFormat.Int16)
            device = QMediaDevices.defaultAudioOutput()
            if device.isNull():
                return False
            sink = QAudioSink(device, fmt, self)
            buffer = QBuffer(self)
            buffer.setData(QByteArray(frames))
            buffer.open(QBuffer.ReadOnly)
            sink.start(buffer)
            if sink.error() != 0:
                sink.stop()
                buffer.close()
                return False
            self._audio_sink = sink
            self._audio_buffer = buffer
            self._audio_clock = True
            return True
        except Exception:
            self._stop_audio_clock()
            return False

    def _stop_audio_clock(self):
        self._audio_clock = False
        sink = self._audio_sink
        self._audio_sink = None
        if sink is not None:
            try:
                sink.stop()
            except Exception:
                pass
            sink.deleteLater()
        buffer = self._audio_buffer
        self._audio_buffer = None
        if buffer is not None:
            try:
                buffer.close()
            except Exception:
                pass
            buffer.deleteLater()

    def _mpv_audio_ready(self, path):
        self._mpv_audio_worker = None
        if not getattr(self, "_mpv_mode", False):
            return
        if self._playback_engine.audio.play(path):
            return
        try:
            if getattr(self, "_mpv_sound", None) is None:
                self._mpv_sound = QSoundEffect(self)
            self._mpv_sound.setSource(QUrl.fromLocalFile(path))
            self._mpv_sound.play()
        except Exception:
            pass

    def _stop_playback(self):
        self._play_requested = False
        if getattr(self, "_mpv_sound", None) is not None:
            self._mpv_sound.stop()
        if getattr(self, "_playback_engine", None) is not None:
            self._playback_engine.stop()
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        if getattr(self, "_mpv_mode", False):
            self._mpv_mode = False
            if getattr(self, "mpv_preview", None) is not None:
                self.mpv_preview.pause()
                self.mpv_preview.hide()
        self._stop_audio_clock()
        self._stop_stream()
        self.timer.stop()
        self._play_clock.invalidate()
        self.is_playing = False
        self.btn_play.setEnabled(True)
        self.btn_play.setText("--- Play")
        if self._preview_sound is not None:
            self._preview_sound.stop()
        if self._preview_audio_temp and os.path.exists(self._preview_audio_temp):
            try:
                os.remove(self._preview_audio_temp)
            except OSError:
                pass
        self._preview_audio_temp = None

    def on_playback_tick(self):
        if getattr(self, "_mpv_mode", False):
            # The shared clock is authoritative; mpv is only the video surface.
            seconds = (self._play_start
                       + self._play_clock.elapsed() / 1000.0
                       * self._play_direction)
            if seconds >= self._play_end - 0.03:
                self.canvas.playhead = self._play_end
                self._stop_playback()
                return
            self.canvas.playhead = max(0.0, seconds)
            self.follow_playhead()
            self.on_playhead(self.canvas.playhead)
            self.canvas.update()
            return
        if not self._play_clock.isValid():
            return
        fps = int(self.project.settings.get("fps", 30) or 30) if self.project else 30
        now = time.monotonic()
        if self._last_playback_tick is not None:
            if now - self._last_playback_tick > (1.0 / max(1, fps)) * 1.8:
                self._dropped_frames += 1
                self.lbl_monitor.setText(
                    f"Fit | drops {self._dropped_frames}")
        self._last_playback_tick = now
        delta = (self._play_clock.elapsed() / 1000.0
                 * self._play_rate * self._play_direction)
        if (self._audio_clock and self._audio_sink is not None
                and self._play_rate == 1.0):
            processed = self._audio_sink.processedUSecs() / 1000000.0
            if processed > 0.0:
                delta = processed * self._play_direction
        seconds = self._play_start + delta
        seconds = round(seconds * fps) / fps
        if self._play_direction > 0 and seconds >= self._play_end:
            self.canvas.playhead = self._play_end
            self._stop_playback()
            if self.loop_enabled:
                self.canvas.playhead = 0.0
                self.on_playhead(0.0)
                QTimer.singleShot(40, self.transport_play)
                return
        elif self._play_direction < 0 and seconds <= 0.0:
            self.canvas.playhead = 0.0
            self._stop_playback()
        else:
            self.canvas.playhead = max(0.0, seconds)
        self.follow_playhead()
        self.on_playhead(self.canvas.playhead)
        self.canvas.update()
        self._ensure_stream()
        self.prefetch_playback()

    def preview_timeline(self):
        if self._preview_timeline_cache is not None:
            return self._preview_timeline_cache
        if any(clip.media_type == "sequence" and clip.sequence_id
               for clip in self.timeline.clips):
            from core.editor.render import flatten_sequences
            self._preview_timeline_cache = flatten_sequences(
                self.timeline, self.sequence_map())
            return self._preview_timeline_cache
        self._preview_timeline_cache = self.timeline
        return self.timeline

    def _current_video_clip(self):
        timeline = self.preview_timeline()
        return next(
            (c for c in timeline.clips
             if c.track == 0 and c.start <= self.canvas.playhead < c.end),
            None)

    def set_preview_scale(self, *_args):
        self.project.settings["preview_scale"] = float(
            self.preview_quality.currentData() or 1.0)
        self._preview_dirty = True
        self.lbl_status_msg.setText(
            f"Preview resolution {self.preview_quality.currentText()}")

    def _stream_size(self):
        width = int(self.project.settings.get("width", 1080))
        height = int(self.project.settings.get("height", 1920))
        factor = min(360.0 / max(1, width), 640.0 / max(1, height), 1.0)
        factor *= max(0.25, min(1.0, float(
            self.project.settings.get("preview_scale", 1.0) or 1.0)))
        return max(16, int(width * factor)), max(16, int(height * factor))

    def _start_stream(self):
        self._stop_stream()
        if not self.is_playing or self._preview_video:
            return
        clip = self._current_video_clip()
        if clip is None or clip.media_type == "image":
            return
        source = self._preview_source(clip)
        if not source or not os.path.exists(source):
            return
        local = max(0.0, self.canvas.playhead - clip.start)
        reverse = self._play_direction < 0
        if reverse:
            start = clip.in_point + self._clip_angle_offset(clip)
            duration = max(0.2, min(15.0, local))
        else:
            start = (clip.in_point + self._clip_angle_offset(clip)
                     + local * clip.speed)
            duration = max(
                0.2, (clip.duration - local) / max(0.25, clip.speed))
        width, height = self._stream_size()
        worker = PlaybackFrameStream(
            source, start, duration,
            int(self.project.settings.get("fps", 30) or 30),
            width, height, self._play_rate, reverse, self)
        worker.frameReady.connect(self._stream_frame)
        worker.failed.connect(self._stream_failed)
        worker.finished.connect(worker.deleteLater)
        self._stream_worker = worker
        self._stream_clip_id = clip.id
        self._stream_start = self.canvas.playhead
        self._stream_end = clip.end if not reverse else clip.start
        worker.start()

    def _ensure_stream(self):
        if self._stream_disabled:
            return
        if not self.is_playing or self._preview_video:
            self._stop_stream()
            return
        clip = self._current_video_clip()
        if clip is None or clip.media_type == "image":
            self._stop_stream()
            return
        worker = self._stream_worker
        if (worker is not None and worker.isRunning()
                and self._stream_clip_id == clip.id):
            if self._play_direction < 0 or (
                    self._stream_start - 0.05 <= self.canvas.playhead
                    <= self._stream_end + 0.2):
                return
        self._start_stream()

    def _stream_frame(self, image, _seconds):
        if not self.is_playing or self._preview_video:
            return
        composed = self._compose_stream_frame(image, self.canvas.playhead)
        self.preview.set_frame(QPixmap.fromImage(composed))

    def _set_preview_pixmap(self, pixmap, compose=True):
        if compose and not self._preview_video:
            image = self._compose_stream_frame(
                pixmap.toImage(), self.canvas.playhead,
                self.preview_timeline())
            pixmap = QPixmap.fromImage(image)
        self.preview.set_frame(pixmap)

    def _apply_preview_grade(self, image, clip):
        """Approximate the Color tab grade in the program monitor.

        Delegates to core.editor.preview_grade (exposure/eq/gamma/
        highlights/shadows/hue/HSL/vibrance/curves/vignette), which
        is fidelity-tested against ffmpeg export frames. LUT files
        remain export-only. Before/after compare bypasses this.
        """
        effects = getattr(clip, "effects", {}) or {}
        try:
            import numpy as np
            from core.editor.preview_grade import (
                apply_preview_grade, grade_is_identity)
        except Exception:
            return image
        if grade_is_identity(effects):
            return image
        rgb = image.convertToFormat(QImage.Format_RGB888)
        width, height = rgb.width(), rgb.height()
        buffer = np.frombuffer(rgb.bits(), dtype=np.uint8)
        stride = rgb.bytesPerLine()
        array = buffer.reshape(height, stride)[:, :width * 3]
        array = array.reshape(height, width, 3).astype(np.float32) / 255.0
        graded = apply_preview_grade(array, effects)
        out = np.clip(graded * 255.0, 0, 255).astype(np.uint8)
        result = QImage(out.tobytes(), width, height, width * 3,
                        QImage.Format_RGB888)
        return result.copy()

    def _compose_stream_frame(self, image, seconds, timeline=None):
        timeline = timeline or self.preview_timeline()
        if not getattr(self, "_compare_before", False):
            base = next(
                (c for c in timeline.clips if c.track == 0
                 and c.role == "video"
                 and c.start <= seconds <= c.end), None)
            if base is not None:
                image = self._apply_preview_grade(image, base)
        image = self._blend_transition(image, seconds, timeline)
        overlays = [clip for clip in timeline.clips
                    if clip.role == "video" and clip.track == 1
                    and clip.start <= seconds <= clip.end]
        captions = [clip for clip in timeline.clips
                    if clip.role == "caption"
                    and clip.start <= seconds <= clip.end]
        adjustments = [clip for clip in timeline.clips
                       if clip.role == "adjustment"
                       and clip.track not in timeline.hidden_tracks
                       and clip.start <= seconds <= clip.end]
        if adjustments and not getattr(self, "_compare_before", False):
            for layer in adjustments:
                image = self._apply_preview_grade(image, layer)
        if not overlays and not captions:
            return image
        result = image.copy()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing, True)
        project_width = max(1, int(self.project.settings.get("width", 1080)))
        project_height = max(1, int(self.project.settings.get("height", 1920)))
        x_scale = result.width() / project_width
        y_scale = result.height() / project_height
        for clip in overlays:
            if clip.media_type != "image":
                continue
            source = self._overlay_images.get(clip.source_path)
            if source is None:
                source = QImage(clip.source_path)
                self._overlay_images[clip.source_path] = source
            if source.isNull():
                continue
            scale = max(0.05, float(clip.scale or 1.0))
            width = max(1, int(source.width() * scale * x_scale))
            height = max(1, int(source.height() * scale * y_scale))
            center_x = result.width() / 2 + clip.position_x * x_scale
            center_y = result.height() / 2 + clip.position_y * y_scale
            painter.setOpacity(max(0.0, min(1.0, clip.opacity)))
            painter.drawImage(
                QRectF(center_x - width / 2, center_y - height / 2,
                       width, height), source)
        painter.setOpacity(1.0)
        if captions:
            text = captions[0].text.strip()
            if text:
                font = painter.font()
                font.setBold(True)
                font.setPixelSize(max(10, int(result.height() * 0.035)))
                painter.setFont(font)
                metrics = QFontMetrics(font)
                box_height = metrics.height() + 10
                painter.fillRect(
                    0, result.height() - box_height, result.width(),
                    box_height, QColor(0, 0, 0, 175))
                painter.setPen(QColor(PAINT["paper"]))
                painter.drawText(
                    QRect(8, result.height() - box_height,
                          result.width() - 16, box_height),
                    Qt.AlignCenter | Qt.TextWordWrap, text)
        painter.end()
        return result

    def _blend_transition(self, image, seconds, timeline):
        """Preview the export transition: blend previous picture clip
        into the current one over its transition window (dissolve/flash/
        fade family; slide/wipe approximated by cross-blend in preview,
        exact in export/mpv composite)."""
        current = next(
            (c for c in timeline.clips if c.track == 0
             and c.start <= seconds < c.end), None)
        if current is None or not current.transition:
            return image
        span = float(current.transition)
        if not (current.start <= seconds <= current.start + span):
            return image
        previous = max(
            (c for c in timeline.clips if c.track == 0
             and c.end <= current.start + 0.001),
            key=lambda c: c.end, default=None)
        if previous is None:
            return image
        prev_image = None
        if previous.media_type == "image" and os.path.exists(
                previous.source_path):
            prev_image = QImage(previous.source_path)
        else:
            cached = self._frame_cache.get(
                (self._preview_source(previous),
                 round(previous.out_point, 3)))
            if cached is not None:
                prev_image = cached.toImage()
        if prev_image is None or prev_image.isNull():
            return image
        progress = max(0.0, min(1.0, (seconds - current.start) / span))
        style = (current.transition_style or "fade").lower()
        result = prev_image.scaled(
            image.size(), Qt.IgnoreAspectRatio,
            Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
        painter = QPainter(result)
        if "flash" in style or "white" in style:
            painter.fillRect(result.rect(), QColor(255, 255, 255,
                             int(255 * (1 - abs(progress - 0.5) * 2))))
            painter.setOpacity(progress)
        elif "black" in style:
            painter.fillRect(result.rect(), QColor(0, 0, 0,
                             int(255 * (1 - abs(progress - 0.5) * 2))))
            painter.setOpacity(progress)
        else:
            painter.setOpacity(progress)
        painter.drawImage(0, 0, image)
        painter.end()
        return result

    def _stream_failed(self, message):
        self._stream_worker = None
        self._stream_disabled = True
        self.lbl_status_msg.setText(f"Playback decoder: {message}")

    def _stop_stream(self):
        worker = self._stream_worker
        self._stream_worker = None
        self._stream_clip_id = None
        if worker is not None:
            worker.stop()
            worker.wait(500)

    def prefetch_playback(self):
        if (not self.is_playing or self._preview_video
                or self._stream_worker is not None
                or self._prefetch_worker is not None):
            return
        clip = next(
            (c for c in self.preview_timeline().clips
             if c.track == 0 and c.start <= self.canvas.playhead <= c.end),
            None)
        if clip is None or clip.media_type == "image":
            return
        fps = int(self.project.settings.get("fps", 30) or 30)
        source_time = (clip.in_point + self._clip_angle_offset(clip)
                       + max(0.0, self.canvas.playhead - clip.start)
                       * clip.speed)
        source = self._preview_source(clip)
        start = source_time
        if any(abs(key[1] - (source_time + 0.5)) < 0.05
               for key in self._prefetch_frames if key[0] == source):
            return
        worker = PlaybackPrefetchWorker(
            source, start, 2.0, fps, self)
        worker.ready.connect(self._prefetch_ready)
        worker.finished.connect(worker.deleteLater)
        self._prefetch_worker = worker
        worker.start()

    def _prefetch_ready(self, frames, source):
        self._prefetch_worker = None
        for seconds, image in frames:
            self._prefetch_frames[(source, round(seconds, 3))] = image
        if len(self._prefetch_frames) > 240:
            for key in list(self._prefetch_frames)[:80]:
                self._prefetch_frames.pop(key, None)
        self.refresh_preview()

    def refresh_preview(self):
        if (self._stream_worker is not None
                and self._stream_worker.isRunning()):
            return
        if getattr(self, "native_preview", None) is not None:
            self.native_preview.hide()
        if (self._preview_video and not self._preview_dirty
                and os.path.exists(self._preview_video)):
            seconds = max(0.0, self.canvas.playhead)
            key = (self._preview_video, round(seconds, 3))
            if key in self._frame_cache:
                self._set_preview_pixmap(
                    self._frame_cache[key], compose=False)
                return
            self._request_frame(self._preview_video, seconds, key)
            return
        timeline = self.preview_timeline()
        hidden = 0 in timeline.hidden_tracks
        clip = None if hidden else next(
            (c for c in timeline.clips
             if c.track == 0 and c.start <= self.canvas.playhead <= c.end), None)
        if clip is None:
            self.preview.setText("No clip at playhead")
            return
        source_time = (clip.in_point + max(
            0.0, self.canvas.playhead - clip.start)
            * max(0.25, min(4.0, clip.speed)))
        preview_source = self._preview_source(clip)
        key = (preview_source, round(source_time, 3))
        if clip.media_type == "image" and os.path.exists(clip.source_path):
            pixmap = self._image_cache.get(clip.source_path)
            if pixmap is None:
                pixmap = QPixmap(clip.source_path)
                if not pixmap.isNull():
                    try:
                        pixmap = pixmap.scaled(
                            720, 1280, Qt.KeepAspectRatio,
                            Qt.SmoothTransformation)
                    except Exception:
                        pass
                    if len(self._image_cache) >= 16:
                        self._image_cache.pop(next(iter(self._image_cache)))
                    self._image_cache[clip.source_path] = pixmap
            if not pixmap.isNull():
                self._frame_cache[key] = pixmap
                self._set_preview_pixmap(pixmap)
                return
        if key in self._frame_cache:
            self._set_preview_pixmap(self._frame_cache[key])
            return
        prefetched = self._prefetch_frames.get(key)
        if prefetched is not None:
            pixmap = QPixmap.fromImage(prefetched)
            self._frame_cache[key] = pixmap
            self._set_preview_pixmap(pixmap)
            return
        self._request_frame(
            self._preview_source(clip), source_time, key)

    def _request_frame(self, source, seconds, key):
        """Async scrub frame service: latest seek wins, stale decodes are
        cancelled/ignored, UI thread never runs ffmpeg."""
        self._frame_generation = getattr(self, "_frame_generation", 0) + 1
        generation = self._frame_generation
        if self._extractor is not None and self._extractor.isRunning():
            self._extractor.cancel()
        self._pending_frame_key = key
        extractor = FrameExtractor(source, seconds, self, generation)
        extractor.ready.connect(
            lambda path, secs, g=generation: self.on_frame(path, secs, g))
        extractor.failed.connect(
            lambda msg, g=generation: self.on_frame_error(msg, g))
        self._extractor = extractor
        extractor.start()

    def on_frame(self, path, _seconds, generation=None):
        if generation is not None and generation != getattr(
                self, "_frame_generation", generation):
            return  # stale scrub frame; a newer seek is in flight
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            if self._pending_frame_key:
                self._frame_cache[self._pending_frame_key] = pixmap
                self._pending_frame_key = None
            self._set_preview_pixmap(
                pixmap, compose=not self._preview_video)

    def on_frame_error(self, message, generation=None):
        if generation is not None and generation != getattr(
                self, "_frame_generation", generation):
            return
        self.preview.setText(f"Preview unavailable\n{message[:180]}")

    def shutdown(self):
        """Flush autosave and clear the crash marker explicitly."""
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        if hasattr(self, "_preset_sync_timer"):
            self._preset_sync_timer.stop()
        if hasattr(self, "_preset_watcher"):
            watched = (self._preset_watcher.files()
                       + self._preset_watcher.directories())
            if watched:
                self._preset_watcher.removePaths(watched)
        self._stop_stream()
        if hasattr(self, "_scope_timer"):
            self._scope_timer.stop()
        if self.project_path:
            try:
                if self._dirty and self.timeline.clips:
                    save_timeline(self.timeline, self.project_path,
                                  create_version=True)
                mark_session_clean(self.project_path)
            except Exception:
                pass
        self.timer.stop()
        self._stop_playback()
        self._stop_audition()
        for worker in (self._extractor, self._preview_worker,
                       self._thumb_worker, self._proxy_worker,
                       self._prefetch_worker, self._track_worker,
                       self._sync_worker,
                       getattr(getattr(self, "canvas", None),
                               "_wave_worker", None),
                       getattr(self, "_voice_worker", None),
                       getattr(self, "_short_worker", None)):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                worker.quit()
                worker.wait(500)
        if self._preview_video and os.path.exists(self._preview_video):
            try:
                os.remove(self._preview_video)
            except OSError:
                pass

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)

    def update_theme(self, theme):
        self.theme_name = theme
        self.canvas.theme_name = theme
        # Keep the editor's dark NLE surface; only the canvas palette follows
        # the application theme.
        self.canvas.update()















