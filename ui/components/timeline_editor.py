"""Timeline Editor widget with polished preview border and placeholder text."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QScrollArea, QFrame, QSizePolicy, QStackedLayout
)
from PySide6.QtGui import QPainter, QPen, QColor, QPolygon
from PySide6.QtCore import QPoint
from ui.theme.tokens import TOKENS

try:
    from PySide6.QtMultimediaWidgets import QVideoWidget
except ImportError:
    QVideoWidget = None

class TimelineCanvas(QWidget):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.setMinimumWidth(1600)
        self.setFixedHeight(220)
        self.playhead_x = 150
        self.segments = []
        self.zoom_scale = 1.0

    def set_segments(self, segments):
        self.segments = segments
        self.update()

    def set_zoom(self, scale: float):
        self.zoom_scale = scale
        self.update()

    def update_theme(self, theme: str):
        self.theme_name = theme
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        c = TOKENS["color"][self.theme_name]

        bg_col = QColor(c["bg_elevated"])
        border_col = QColor(c["border"])
        accent_col = QColor(c["accent"])
        success_col = QColor(c.get("success", "#28a745"))
        info_col = QColor(c.get("info", "#17a2b8"))

        painter.fillRect(self.rect(), QColor(c["bg_base"]))

        track_h = 45
        spacing = 6
        y = 10

        tracks = [
            ("Video Track", accent_col, "video"),
            ("Narration Audio", info_col, "narration"),
            ("Original Audio", success_col, "original"),
            ("Captions", accent_col, "captions")
        ]

        for idx, (t_name, col, t_type) in enumerate(tracks):
            painter.setPen(border_col)
            painter.setBrush(bg_col)
            painter.drawRoundedRect(10, y, self.width() - 20, track_h, 4, 4)

            painter.setPen(QColor(c["text_primary"]))
            painter.drawText(20, y + 26, t_name)

            painter.setBrush(col)
            painter.setPen(Qt.NoPen)

            if self.segments:
                for seg in self.segments:
                    if isinstance(seg, dict):
                        visual = seg.get("visual", {})
                        audio = seg.get("audio", {})
                        dialogue = seg.get("dialogue", [])
                    else:
                        visual = getattr(seg, "visual", {})
                        if hasattr(visual, "__dict__"):
                            visual = visual.__dict__
                        audio = getattr(seg, "audio", {})
                        if hasattr(audio, "__dict__"):
                            audio = audio.__dict__
                        dialogue = getattr(seg, "dialogue", [])
                        dialogue = [d.__dict__ if hasattr(d, "__dict__") else d for d in dialogue]

                    start = float(visual.get("start", 0.0) or 0.0)
                    end = float(visual.get("end", 5.0) or 5.0)
                    if end <= start:
                        end = start + 3.0

                    duration = max(20, int((end - start) * 40 * self.zoom_scale))
                    start_x = int(start * 40 * self.zoom_scale)

                    if t_type == "video":
                        painter.drawRoundedRect(150 + start_x, y + 8, duration, track_h - 16, 3, 3)
                    elif t_type == "narration":
                        raw_dur = audio.get("duration") if isinstance(audio, dict) else getattr(audio, "duration", None)
                        dur = float(raw_dur) if raw_dur is not None else (end - start)
                        n_dur = max(20, int(dur * 40 * self.zoom_scale))
                        painter.drawRoundedRect(150 + start_x, y + 8, n_dur, track_h - 16, 3, 3)
                    elif t_type == "original":
                        painter.drawRoundedRect(150 + start_x, y + 8, duration, track_h - 16, 3, 3)
                    elif t_type == "captions":
                        if dialogue:
                            for d in dialogue:
                                d_start = float(d.get("start", start) or start)
                                d_end = float(d.get("end", end) or end)
                                d_dur = max(15, int((d_end - d_start) * 40 * self.zoom_scale))
                                d_x = int(d_start * 40 * self.zoom_scale)
                                painter.drawRoundedRect(150 + d_x, y + 8, d_dur, track_h - 16, 3, 3)
                        else:
                            painter.drawRoundedRect(150 + start_x, y + 8, duration, track_h - 16, 3, 3)
            else:
                painter.drawRoundedRect(150, y + 8, 200, track_h - 16, 3, 3)

            y += track_h + spacing

        # Playhead
        painter.setPen(QPen(accent_col, 1))
        painter.drawLine(self.playhead_x, 0, self.playhead_x, self.height())

        painter.setBrush(accent_col)
        diamond = QPolygon([
            QPoint(self.playhead_x, 0),
            QPoint(self.playhead_x - 5, -6),
            QPoint(self.playhead_x, -12),
            QPoint(self.playhead_x + 5, -6)
        ])
        diamond.translate(0, 12)
        painter.drawPolygon(diamond)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.playhead_x = max(10, min(event.position().x(), self.width() - 10))
            self.update()
        super().mousePressEvent(event)


class TimelineEditorView(QWidget):
    kdenliveRequested = Signal()

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.is_playing = False
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.on_playback_tick)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # Top half (60%): Video Preview Player with subtle border and placeholder text
        self.preview_container = QFrame()
        self.preview_container.setObjectName("previewContainer")
        p_layout = QVBoxLayout(self.preview_container)
        p_layout.setContentsMargins(0, 0, 0, 0)

        preview_stack = QStackedLayout()
        preview_stack.setStackingMode(QStackedLayout.StackAll)

        if QVideoWidget is not None:
            self.video_widget = QVideoWidget()
        else:
            self.video_widget = QLabel()
        self.video_widget.setStyleSheet("background-color: #000000; border-radius: 6px;")
        preview_stack.addWidget(self.video_widget)

        self.lbl_preview_placeholder = QLabel("Timeline Preview")
        self.lbl_preview_placeholder.setAlignment(Qt.AlignCenter)
        preview_stack.addWidget(self.lbl_preview_placeholder)

        p_layout.addLayout(preview_stack)
        main_layout.addWidget(self.preview_container, stretch=6)

        # Bottom half (40%): Timeline Tracks & Controls
        timeline_container = QFrame()
        timeline_container.setObjectName("timelineContainer")
        t_layout = QVBoxLayout(timeline_container)
        t_layout.setContentsMargins(8, 8, 8, 8)
        t_layout.setSpacing(6)

        ctrl_bar = QHBoxLayout()
        self.btn_play = QPushButton("▶ Play")
        self.btn_play.setFixedWidth(80)
        self.btn_play.clicked.connect(self.toggle_playback)
        ctrl_bar.addWidget(self.btn_play)

        self.lbl_timecode = QLabel("00:00:00:00")
        self.lbl_timecode.setStyleSheet("font-family: monospace; font-size: 14px; font-weight: bold;")
        ctrl_bar.addWidget(self.lbl_timecode)
        ctrl_bar.addStretch()

        ctrl_bar.addWidget(QLabel("Zoom:"))
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(120)
        self.zoom_slider.valueChanged.connect(self.on_zoom_changed)
        ctrl_bar.addWidget(self.zoom_slider)
        self.btn_kdenlive = QPushButton("Open in Kdenlive")
        self.btn_kdenlive.setToolTip(
            "Export this assembly as a .kdenlive project and open it in Kdenlive.")
        self.btn_kdenlive.clicked.connect(self.kdenliveRequested.emit)
        ctrl_bar.addWidget(self.btn_kdenlive)
        t_layout.addLayout(ctrl_bar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.canvas = TimelineCanvas(theme=self.theme_name)
        self.scroll_area.setWidget(self.canvas)
        t_layout.addWidget(self.scroll_area)

        main_layout.addWidget(timeline_container, stretch=4)
        self.update_theme(self.theme_name)

    def set_project_segments(self, segments):
        self.canvas.set_segments(segments)

    def toggle_playback(self):
        self.is_playing = not self.is_playing
        if self.is_playing:
            self.btn_play.setText("⏸ Pause")
            self.timer.start()
        else:
            self.btn_play.setText("▶ Play")
            self.timer.stop()

    def on_playback_tick(self):
        x = self.canvas.playhead_x + 3
        if x > self.canvas.width() - 20:
            x = 150
        self.canvas.playhead_x = x
        self.canvas.update()

        seconds = max(0, (x - 150) / 40.0)
        m = int(seconds // 60)
        s = int(seconds % 60)
        ms = int((seconds % 1) * 100)
        self.lbl_timecode.setText(f"{m:02d}:{s:02d}:{ms:02d}:00")

    def on_zoom_changed(self, val):
        scale = val / 100.0
        self.canvas.set_zoom(scale)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"background-color: {c['bg_base']};")
        self.preview_container.setStyleSheet(f"background-color: {c['bg_surface']}; border: 1px solid {c['border']}; border-radius: 8px;")
        self.lbl_preview_placeholder.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {c['text_secondary']}; background: transparent;")

        timeline_container = self.findChild(QFrame, "timelineContainer")
        if timeline_container:
            timeline_container.setStyleSheet(f"background-color: {c['bg_surface']}; border: 1px solid {c['border']}; border-radius: 8px;")

        self.btn_play.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 6px 12px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: {c['accent_hover']}; }}
        """)
        self.lbl_timecode.setStyleSheet(f"font-family: monospace; font-size: 14px; font-weight: bold; color: {c['text_primary']}; background: transparent;")
        self.canvas.update_theme(theme)
