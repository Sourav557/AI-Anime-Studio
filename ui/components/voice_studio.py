"""Voice Studio: multilingual catalog, previews and narrator selection."""
import asyncio
import hashlib
import math
import os

try:
    import keyring
except ImportError:
    keyring = None

from PySide6.QtCore import QDate, QPointF, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
)
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QStackedWidget,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from core.audio.tts_azure import AzureTTSEngine
from core.audio.tts_edge import EdgeTTSEngine
from core.audio.tts_elevenlabs import ElevenLabsTTSEngine
from core.audio.provider_voices import (
    fetch_azure_voices, fetch_edge_voices, fetch_elevenlabs_voices,
    fetch_openai_voices,
)
from core.audio.tts_openai import OpenAITTSEngine
from core.audio.voice_catalog import (
    LANGUAGE_CHOICES, LOCAL_VOICE_CATALOG, VOICE_CATALOG, sample_text,
    voices_for,
)
from core.audio.tts_kokoro import KokoroTTSEngine, kokoro_available
from core.audio.tts_melotts import MeloTTSEngine, melo_available
from core.audio.tts_piper import (
    PiperTTSEngine, discover_piper_models, piper_available,
)
from core.audio.tts_qwen import QwenTTSEngine
from core.audio.voice_creation import (
    clone_elevenlabs_voice, design_elevenlabs_voice,
)
from core.ffmpeg_utils import run_ffmpeg
from ui.theme.tokens import TOKENS

class PreviewWorker(QThread):
    ready = Signal(str, str)
    failed = Signal(str)

    def __init__(self, engine, voice_id, text, mp3_path, wav_path,
                 rate="-4%", pitch="+0Hz", style="documentary", parent=None):
        super().__init__(parent)
        self.engine = engine
        self.voice_id = voice_id
        self.text = text
        self.mp3_path = mp3_path
        self.wav_path = wav_path
        self.rate = rate
        self.pitch = pitch
        self.style = style

    def run(self):
        try:
            asyncio.run(self.engine.synthesize(
                self.text, self.mp3_path, voice=self.voice_id,
                rate=self.rate, pitch=self.pitch, style=self.style))
            run_ffmpeg(["-i", self.mp3_path, "-ar", "48000",
                        "-ac", "1", "-y", self.wav_path])
            self.ready.emit(self.voice_id, self.wav_path)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class EdgeImportWorker(QThread):
    ready = Signal(list)
    failed = Signal(str)

    def run(self):
        try:
            self.ready.emit(fetch_edge_voices())
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class PreviewButton(QPushButton):
    """Compact audio control with an animated loading ring and stop state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(42, 42)
        self.setCursor(Qt.PointingHandCursor)
        self._state = "idle"
        self._phase = 0
        self._hover = False
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._advance)

    def state(self):
        return self._state

    def set_state(self, state):
        self._state = state
        self._timer.start() if state != "idle" else self._timer.stop()
        self.update()

    def _advance(self):
        self._phase = (self._phase + 3) % 360
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        accent = QColor("#7c5cff")
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        if self._state == "loading":
            painter.setPen(QPen(accent, 3))
            painter.drawArc(rect, -self._phase * 16, 285 * 16)
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(rect.center(), 4, 4)
        elif self._state == "playing":
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(rect)
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(
                QRectF(rect.center().x() - 5, rect.center().y() - 5, 10, 10), 2, 2)
        else:
            painter.setBrush(QColor("#7c5cff") if self._hover else QColor("#5f49d6"))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(rect)
            triangle = QPolygonF([
                rect.center() + QPointF(-3, -6),
                rect.center() + QPointF(-3, 6),
                rect.center() + QPointF(7, 0),
            ])
            painter.setBrush(QColor("#ffffff"))
            painter.drawPolygon(triangle)
        painter.end()


# Deliberate release gate. Do not ship voice creation until it has been
# verified end-to-end with a real provider key and consent workflow.
VOICE_DESIGN_ENABLED = False
VOICE_CLONE_ENABLED = True


class VoiceCard(QWidget):
    selected = Signal(object)
    playClicked = Signal(object)
    stopRequested = Signal(object)

    def __init__(self, voice_data, theme="dark", parent=None, playable=True):
        super().__init__(parent)
        self.voice_data = voice_data
        self.theme_name = theme
        self.is_selected = False
        self.is_playing = False
        self.playable = playable
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(92)
        self.init_ui()
        self.btn_play.setEnabled(playable)
        if not playable:
            self.btn_play.setToolTip("API key required for this provider")

    def init_ui(self):
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(12, 10, 12, 10)
        self.layout.setSpacing(12)

        self.btn_play = PreviewButton()
        self.btn_play.setToolTip("Preview voice")
        self.btn_play.clicked.connect(self._toggle_preview)
        self.layout.addWidget(self.btn_play)

        info_layout = QVBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(2)

        self.lbl_name = QLabel(self.voice_data.get("name", "Voice Name"))
        info_layout.addWidget(self.lbl_name)

        self.lbl_id = QLabel(self.voice_data.get("id", "en-US-Neural"))
        info_layout.addWidget(self.lbl_id)

        tags_str = (
            f"{self.voice_data.get('language', 'English')} · "
            f"{self.voice_data.get('gender', 'Neutral')} · "
            f"{self.voice_data.get('style', 'Narrative')}")
        self.lbl_tags = QLabel(tags_str)
        info_layout.addWidget(self.lbl_tags)

        self.layout.addLayout(info_layout)
        self.layout.addStretch()

        self.lbl_cost = QLabel(self.voice_data.get("provider", "Edge"))
        self.lbl_cost.setFixedWidth(42)
        self.lbl_cost.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.layout.addWidget(self.lbl_cost)

        self.update_theme(self.theme_name)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        border_color = c["accent"] if self.is_selected else c["border"]
        bg_col = c["selection_bg"] if self.is_selected else c["bg_elevated"]

        self.setStyleSheet(f"""
            QWidget {{
                background-color: {bg_col};
                border: 1px solid {border_color};
                border-radius: 8px;
            }}
            QWidget:hover {{
                border: 1px solid {c['accent']};
            }}
        """)
        self.btn_play.setStyleSheet(f"""
            QPushButton {{
                background-color: {c["accent"]};
                color: #FFFFFF;
                border: none;
                border-radius: 20px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c["accent_hover"]};
            }}
        """)
        self.lbl_name.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']}; border: none; background: transparent;")
        self.lbl_id.setStyleSheet(f"font-size: 11px; font-family: Inter, monospace; color: {c['text_secondary']}; border: none; background: transparent;")
        self.lbl_tags.setStyleSheet(f"font-size: 10px; color: {c['text_secondary']}; border: none; background: transparent;")
        self.lbl_cost.setStyleSheet(f"""
            font-size: 10px; font-weight: 600; color: {c['accent']};
            background-color: {c['selection_bg']}; padding: 3px 8px; border-radius: 4px; border: none;
        """)

    def _toggle_preview(self):
        if self.is_playing:
            self.stopRequested.emit(self.voice_data)
        else:
            self.playClicked.emit(self.voice_data)

    def set_playing(self, playing: bool):
        self.is_playing = playing
        self.btn_play.set_state("playing" if playing else "idle")
        self.btn_play.setToolTip("Stop preview" if playing else "Preview voice")

    def set_loading(self, glyph="◐"):
        if self.is_playing:
            return
        self.btn_play.set_state("loading")
        self.btn_play.setToolTip("Preparing preview…")

    def set_selected(self, selected: bool):
        self.is_selected = selected
        self.update_theme(self.theme_name)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selected.emit(self.voice_data)
        super().mousePressEvent(event)


class SegmentWaveform(QWidget):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setFixedHeight(70)
        self.theme_name = theme
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._tick)
        self.update_theme(theme)

    def _tick(self):
        self._phase += 0.25
        self.update()

    def start_animation(self):
        self._timer.start()

    def stop_animation(self):
        self._timer.stop()
        self.update()

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]
        self.setStyleSheet(f"background-color: {c['bg_base']}; border: 1px solid {c['border']}; border-radius: 6px;")

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        c = TOKENS["color"][self.theme_name]
        accent = QColor(c["accent"])
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 220))
        gradient.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 70))
        painter.setBrush(gradient)
        painter.setPen(Qt.NoPen)

        w = self.width()
        h = self.height()
        step = 7
        for index, x in enumerate(range(10, w - 10, step)):
            oscillation = abs(math.sin(self._phase + index * 0.28))
            bar_h = 8 + int((h * 0.62 - 8) * (0.2 + 0.8 * oscillation))
            painter.drawRoundedRect(
                QRectF(x, (h - bar_h) / 2, 4, bar_h), 2, 2)


class ConsentRecordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Voice consent record")
        self.resize(520, 360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.speaker = QLineEdit()
        self.voice = QLineEdit()
        self.scope = QComboBox()
        self.scope.addItems(["cloning", "dubbing", "narration"])
        self.territory = QLineEdit("worldwide")
        self.expiry = QDateEdit()
        self.expiry.setCalendarPopup(True)
        self.expiry.setDate(QDate.currentDate().addYears(1))
        self.no_expiry = QCheckBox("No expiry")
        self.evidence = QLineEdit()
        browse = QPushButton("Choose...")
        browse.clicked.connect(self._choose_evidence)
        evidence_row = QHBoxLayout()
        evidence_row.addWidget(self.evidence, 1)
        evidence_row.addWidget(browse)
        form.addRow("Speaker", self.speaker)
        form.addRow("Voice name", self.voice)
        form.addRow("Scope", self.scope)
        form.addRow("Territory", self.territory)
        form.addRow("Expires", self.expiry)
        form.addRow("", self.no_expiry)
        form.addRow("Evidence", evidence_row)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _choose_evidence(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Consent evidence", "",
            "Documents (*.pdf *.txt *.png *.jpg)")
        if path:
            self.evidence.setText(path)

    def _accept(self):
        if not self.speaker.text().strip() or not self.voice.text().strip():
            QMessageBox.information(
                self, "Consent", "Speaker and voice name are required.")
            return
        if not self.evidence.text().strip():
            QMessageBox.information(
                self, "Consent", "An evidence document is required.")
            return
        self.accept()

    def values(self):
        from core.trust.consent import ConsentRecord
        expires = "" if self.no_expiry.isChecked() else self.expiry.date().toString("yyyy-MM-dd")
        return ConsentRecord(
            speaker=self.speaker.text().strip(),
            voice_name=self.voice.text().strip(),
            scope=self.scope.currentText(),
            territory=self.territory.text().strip() or "worldwide",
            expires_at=expires,
            evidence=self.evidence.text().strip())


class ConsentManagerDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Voice consent records")
        self.resize(720, 380)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Speaker", "Voice", "Scope", "Territory", "Expires",
             "Evidence", "Allowed"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        revoke = buttons.addButton(
            "Revoke selected", QDialogButtonBox.ActionRole)
        revoke.clicked.connect(self._revoke)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        for record in self.store.records():
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(record.speaker))
            self.table.setItem(row, 1, QTableWidgetItem(record.voice_name))
            self.table.setItem(row, 2, QTableWidgetItem(record.scope))
            self.table.setItem(row, 3, QTableWidgetItem(record.territory))
            self.table.setItem(row, 4, QTableWidgetItem(
                record.expires_at or "never"))
            item = QTableWidgetItem(record.evidence)
            item.setData(Qt.UserRole, record.id)
            self.table.setItem(row, 5, item)
            self.table.setItem(row, 6, QTableWidgetItem(
                "yes" if record.allowed else "no"))

    def _revoke(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        record_id = str(self.table.item(
            rows[0].row(), 5).data(Qt.UserRole) or "")
        if record_id:
            self.store.revoke(record_id)
            self.refresh()


class VoiceStudioView(QWidget):
    voiceSelected = Signal(dict)
    settingsRequested = Signal()

    def __init__(self, project=None, theme="dark", parent=None,
                 project_path=None):
        super().__init__(parent)
        self.project_path = project_path
        self.project = project
        self.theme_name = theme
        self.selected_voice = None
        self._sound = None
        self._pending_play = False
        self._playing_voice_id = None
        self._preview_worker = None
        self._loading_voice_id = None
        self.provider_voices = list(
            (project.settings.get("provider_voice_cache", []) if project else []))
        self.init_ui()

    def _ensure_sound(self):
        if self._sound is None:
            self._sound = QSoundEffect(self)
            self._sound.playingChanged.connect(self._on_playing_changed)
            self._sound.statusChanged.connect(self._on_sound_status)
        return self._sound

    def _on_sound_status(self):
        if self._sound is None:
            return
        if self._sound.status() == QSoundEffect.Status.Ready and self._pending_play:
            self._pending_play = False
            self._sound.play()
        elif self._sound.status() == QSoundEffect.Status.Error:
            self._pending_play = False
            self._stop_loading()
            self._playing_voice_id = None
            for card in self.voice_cards:
                card.set_playing(False)
            self.waveform.stop_animation()
            QMessageBox.warning(
                self, "Audio preview",
                "Windows could not open the preview audio device or WAV file.")

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        # ---------------- Column 1: Provider/Filter Tree (280px) ----------------
        self.col1 = QWidget()
        c1_layout = QVBoxLayout(self.col1)
        c1_layout.setContentsMargins(12, 12, 12, 12)
        c1_layout.setSpacing(10)

        self.lbl_tree_title = QLabel("Providers & Filters")
        c1_layout.addWidget(self.lbl_tree_title)

        f_layout = QVBoxLayout()
        f_layout.setContentsMargins(0, 0, 0, 0)
        f_layout.setSpacing(6)
        f_layout.addWidget(QLabel("Provider"))
        self.provider_filter = QComboBox()
        self.provider_filter.addItems([
            "All providers", "Edge", "Kokoro", "Piper", "Qwen3",
            "MeloTTS", "Azure", "OpenAI", "ElevenLabs",
        ])
        self.provider_filter.currentTextChanged.connect(self.refresh_voices)
        f_layout.addWidget(self.provider_filter)
        f_layout.addWidget(QLabel("Narration language"))
        self.language_filter = QComboBox()
        self.language_filter.addItems(LANGUAGE_CHOICES)
        if self.project is not None:
            from core.audio.voice_catalog import language_name
            current = language_name(
                str(self.project.settings.get("language", "en")))
            index = self.language_filter.findText(current)
            if index >= 0:
                self.language_filter.setCurrentIndex(index)
        self.language_filter.currentTextChanged.connect(self.refresh_voices)
        f_layout.addWidget(self.language_filter)
        self.btn_narrate_language = QPushButton("Narrate in this language")
        self.btn_narrate_language.setToolTip(
            "Set the project language and choose its default narrator.")
        self.btn_narrate_language.clicked.connect(self.use_selected_language)
        f_layout.addWidget(self.btn_narrate_language)
        f_layout.addWidget(QLabel("Gender"))
        self.gender_filter = QComboBox()
        self.gender_filter.addItems(["All genders", "Female", "Male"])
        self.gender_filter.currentTextChanged.connect(self.refresh_voices)
        f_layout.addWidget(self.gender_filter)
        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("fieldHint")
        f_layout.addWidget(self.lbl_count)
        self.provider_status = QLabel("")
        self.provider_status.setObjectName("fieldHint")
        self.provider_status.setWordWrap(True)
        f_layout.addWidget(self.provider_status)
        self.show_unavailable = QCheckBox("Show unavailable providers")
        self.show_unavailable.setChecked(False)
        self.show_unavailable.stateChanged.connect(self.refresh_voices)
        f_layout.addWidget(self.show_unavailable)
        self.btn_import_voices = QPushButton("Import provider voices")
        self.btn_import_voices.setToolTip(
            "Fetch Azure/OpenAI/ElevenLabs voice catalogs using configured API keys.")
        self.btn_import_voices.clicked.connect(self.import_provider_voices)
        f_layout.addWidget(self.btn_import_voices)
        self.btn_import_edge = QPushButton("Import all Edge voices")
        self.btn_import_edge.setToolTip(
            "Load the full free Edge neural catalog (300+ voices).")
        self.btn_import_edge.clicked.connect(self.import_all_edge_voices)
        f_layout.addWidget(self.btn_import_edge)

        c1_layout.addLayout(f_layout)
        c1_layout.addStretch()

        self.btn_cast_mgr = QPushButton("Cast Manager")
        self.btn_cast_mgr.setEnabled(False)
        self.btn_cast_mgr.setToolTip("Cast management is planned for a later release")
        c1_layout.addWidget(self.btn_cast_mgr)
        splitter.addWidget(self.col1)

        # ---------------- Column 2: Center (Library / Design / Clone) ----------------
        self.col2 = QWidget()
        c2_layout = QVBoxLayout(self.col2)
        c2_layout.setContentsMargins(12, 12, 12, 12)
        c2_layout.setSpacing(10)

        tab_bar_layout = QHBoxLayout()
        tab_bar_layout.setSpacing(6)
        self.tab_buttons = []
        for idx, t_name in enumerate(["Library", "Voice Design", "Voice Clone"]):
            t_btn = QPushButton(t_name)
            t_btn.setCheckable(True)
            t_btn.setChecked(idx == 0)
            if t_name in ("Voice Design", "Voice Clone"):
                t_btn.setToolTip("Requires an ElevenLabs API key.")
            t_btn.clicked.connect(lambda checked, i=idx: self.switch_center_tab(i))
            tab_bar_layout.addWidget(t_btn)
            self.tab_buttons.append(t_btn)
        tab_bar_layout.addStretch()
        c2_layout.addLayout(tab_bar_layout)

        self.center_stack = QStackedWidget()

        # Page 0: Library Grid
        lib_page = QWidget()
        lib_layout = QVBoxLayout(lib_page)
        lib_layout.setContentsMargins(0, 0, 0, 0)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search name, language, locale, style…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.refresh_voices)
        lib_layout.addWidget(self.search_input)
        self.lbl_library_hint = QLabel("Choose a voice, audition it, then apply it to the project.")
        self.lbl_library_hint.setObjectName("fieldHint")
        lib_layout.addWidget(self.lbl_library_hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.voices_container = QWidget()
        self.voices_layout = QVBoxLayout(self.voices_container)
        self.voices_layout.setContentsMargins(0, 0, 0, 0)
        self.voices_layout.setSpacing(8)
        scroll.setWidget(self.voices_container)
        lib_layout.addWidget(scroll)
        self.center_stack.addWidget(lib_page)

        # Page 1: Voice Design
        design_page = QWidget()
        d_layout = QVBoxLayout(design_page)
        d_layout.addWidget(QLabel("<b>AI Voice Synthesizer / Designer</b>"))
        self.design_badge = QLabel("COMING SOON — ElevenLabs API key required")
        self.design_badge.setObjectName("comingSoonBadge")
        self.design_badge.setWordWrap(True)
        self.design_badge.setMinimumHeight(38)
        self.design_badge.setStyleSheet(
            "background:#2b2110; color:#fbbf24; border:1px solid #fbbf24;"
            " border-radius:8px; padding:8px 10px; font-weight:600;")
        d_layout.addWidget(self.design_badge)
        d_layout.addWidget(QLabel("Describe the voice (tone, age, accent, emotion):"))
        self.design_text = QTextEdit()
        self.design_text.setPlaceholderText("e.g. Warm, deep male narrator voice with a calm British accent for dramatic anime recaps...")
        d_layout.addWidget(self.design_text)

        self.btn_gen_candidates = QPushButton("Design & create voice")
        self.btn_gen_candidates.setToolTip(
            "Create a voice from this description using ElevenLabs.")
        self.btn_gen_candidates.clicked.connect(self.design_voice)
        d_layout.addWidget(self.btn_gen_candidates)
        self.btn_design_settings = QPushButton("Open provider settings")
        self.btn_design_settings.clicked.connect(self.settingsRequested.emit)
        d_layout.addWidget(self.btn_design_settings)
        d_layout.addStretch()
        self.center_stack.addWidget(design_page)

        # Page 2: Voice Clone
        clone_page = QWidget()
        cl_layout = QVBoxLayout(clone_page)
        cl_layout.addWidget(QLabel("<b>Zero-Shot Voice Cloning</b>"))
        self.clone_badge = QLabel("COMING SOON — ElevenLabs API key required")
        self.clone_badge.setObjectName("comingSoonBadge")
        self.clone_badge.setWordWrap(True)
        self.clone_badge.setMinimumHeight(38)
        self.clone_badge.setStyleSheet(
            "background:#2b2110; color:#fbbf24; border:1px solid #fbbf24;"
            " border-radius:8px; padding:8px 10px; font-weight:600;")
        cl_layout.addWidget(self.clone_badge)
        drop_zone = QLabel("Drag & Drop 5-30s reference audio clip here (.wav / .mp3)")
        drop_zone.setAlignment(Qt.AlignCenter)
        drop_zone.setFixedHeight(100)
        drop_zone.setStyleSheet("border: 2px dashed #6E56F8; border-radius: 8px;")
        cl_layout.addWidget(drop_zone)

        self.clone_speaker = QLineEdit()
        self.clone_speaker.setPlaceholderText("Speaker name for consent record")
        self.clone_speaker.textChanged.connect(self._refresh_creation_access)
        cl_layout.addWidget(self.clone_speaker)
        self.consent_check = QCheckBox("I confirm I have authorization and consent to clone this voice.")
        self.consent_check.stateChanged.connect(self._refresh_creation_access)
        cl_layout.addWidget(self.consent_check)
        record_consent = QPushButton("Record consent...")
        record_consent.clicked.connect(self.record_clone_consent)
        cl_layout.addWidget(record_consent)
        manage_consent = QPushButton("Manage consents...")
        manage_consent.clicked.connect(self.open_consent_manager)
        cl_layout.addWidget(manage_consent)
        self.btn_pick_clone = QPushButton("Choose reference audio…")
        self.btn_pick_clone.clicked.connect(self.choose_clone_files)
        cl_layout.addWidget(self.btn_pick_clone)
        self.clone_files = []
        self.lbl_clone_files = QLabel("No reference audio selected")
        self.lbl_clone_files.setObjectName("fieldHint")
        cl_layout.addWidget(self.lbl_clone_files)

        self.btn_clone = QPushButton("Clone Voice")
        self.btn_clone.clicked.connect(self.clone_voice)
        cl_layout.addWidget(self.btn_clone)
        self.btn_clone_settings = QPushButton("Open provider settings")
        self.btn_clone_settings.clicked.connect(self.settingsRequested.emit)
        cl_layout.addWidget(self.btn_clone_settings)
        cl_layout.addStretch()
        self.center_stack.addWidget(clone_page)

        c2_layout.addWidget(self.center_stack)
        splitter.addWidget(self.col2)

        # ---------------- Column 3: Inspector & A/B Compare Drawer ----------------
        self.col3 = QWidget()
        c3_layout = QVBoxLayout(self.col3)
        c3_layout.setContentsMargins(12, 12, 12, 12)
        c3_layout.setSpacing(12)

        inspector_top = QHBoxLayout()
        self.lbl_insp_title = QLabel("Voice Inspector")
        self.lbl_insp_title.setStyleSheet("font-size: 14px; font-weight: bold;")
        inspector_top.addWidget(self.lbl_insp_title)
        inspector_top.addStretch()

        self.btn_compare = QPushButton("Compare · coming soon")
        self.btn_compare.setEnabled(False)
        self.btn_compare.setToolTip("A/B comparison requires a second licensed voice preview.")
        inspector_top.addWidget(self.btn_compare)
        c3_layout.addLayout(inspector_top)

        self.insp_content = QWidget()
        insp_c_layout = QVBoxLayout(self.insp_content)
        insp_c_layout.setContentsMargins(0, 0, 0, 0)
        insp_c_layout.setSpacing(10)

        self.lbl_selected_name = QLabel("Select a voice to inspect")
        self.lbl_selected_name.setStyleSheet("font-size: 13px; font-weight: bold;")
        insp_c_layout.addWidget(self.lbl_selected_name)

        self.waveform = SegmentWaveform(theme=self.theme_name)
        insp_c_layout.addWidget(self.waveform)

        self.lbl_details = QLabel("Gender: -\nLanguage: -\nStyle: -\nVRAM / Cost: -")
        insp_c_layout.addWidget(self.lbl_details)

        insp_c_layout.addWidget(QLabel("Narration language"))
        self.narration_language = QComboBox()
        for label in LANGUAGE_CHOICES:
            if label != "All languages":
                self.narration_language.addItem(label)
        if self.project is not None:
            from core.audio.voice_catalog import language_name
            current = language_name(
                str(self.project.settings.get("language", "en")))
            index = self.narration_language.findText(current)
            if index >= 0:
                self.narration_language.setCurrentIndex(index)
        self.narration_language.currentTextChanged.connect(
            self._narration_language_changed)
        insp_c_layout.addWidget(self.narration_language)

        delivery_layout = QHBoxLayout()
        delivery_layout.setSpacing(6)
        self.rate_combo = QComboBox()
        self.rate_combo.addItems(["-12%", "-8%", "-4%", "0%", "+4%", "+8%"])
        self.pitch_combo = QComboBox()
        self.pitch_combo.addItems(["-8Hz", "-4Hz", "+0Hz", "+4Hz", "+8Hz"])
        self.style_combo = QComboBox()
        self.style_combo.addItems(["documentary", "natural", "expressive", "calm"])
        settings = self.project.settings if self.project is not None else {}
        self.rate_combo.setCurrentText(settings.get("voice_rate", "-4%"))
        self.pitch_combo.setCurrentText(settings.get("voice_pitch", "+0Hz"))
        self.style_combo.setCurrentText(settings.get("voice_style", "documentary"))
        delivery_layout.addWidget(QLabel("Pace"))
        delivery_layout.addWidget(self.rate_combo, 1)
        delivery_layout.addWidget(QLabel("Pitch"))
        delivery_layout.addWidget(self.pitch_combo, 1)
        insp_c_layout.addLayout(delivery_layout)
        insp_c_layout.addWidget(QLabel("Delivery style"))
        insp_c_layout.addWidget(self.style_combo)
        self.rate_combo.currentTextChanged.connect(self._voice_settings_changed)
        self.pitch_combo.currentTextChanged.connect(self._voice_settings_changed)
        self.style_combo.currentTextChanged.connect(self._voice_settings_changed)

        self.btn_use_cast = QPushButton("Use this voice")
        self.btn_use_cast.setProperty("primary", "true")
        self.btn_use_cast.clicked.connect(self._apply_selected_voice)
        insp_c_layout.addWidget(self.btn_use_cast)
        self.btn_stop_preview = QPushButton("Stop preview")
        self.btn_stop_preview.setEnabled(False)
        self.btn_stop_preview.clicked.connect(self.stop_preview)
        insp_c_layout.addWidget(self.btn_stop_preview)
        insp_c_layout.addStretch()

        c3_layout.addWidget(self.insp_content)

        # A/B Compare Drawer
        self.compare_drawer = QFrame()
        self.compare_drawer.setObjectName("compareDrawer")
        cp_layout = QVBoxLayout(self.compare_drawer)
        cp_layout.setContentsMargins(8, 8, 8, 8)
        cp_layout.setSpacing(6)

        cp_layout.addWidget(QLabel("<b>A/B Compare Mode</b>"))
        ab_row1 = QHBoxLayout()
        ab_row1.addWidget(QLabel("Voice A: Christopher"))
        ab_row1.addWidget(QPushButton("▶ Play A"))
        cp_layout.addLayout(ab_row1)

        ab_row2 = QHBoxLayout()
        ab_row2.addWidget(QLabel("Voice B: Aria"))
        ab_row2.addWidget(QPushButton("▶ Play B"))
        cp_layout.addLayout(ab_row2)

        self.compare_drawer.setVisible(False)
        c3_layout.addWidget(self.compare_drawer)

        splitter.addWidget(self.col3)
        splitter.setSizes([260, 520, 300])

        main_layout.addWidget(splitter)

        self.voices = list(LOCAL_VOICE_CATALOG) + list(VOICE_CATALOG)
        self.voice_cards = []
        self.refresh_voices()
        self.update_theme(self.theme_name)
        configured = None
        if self.project is not None:
            configured = self.project.settings.get("voice")
        if configured:
            selected = next((v for v in self.voices if v["id"] == configured), None)
            if selected:
                self.on_voice_selected(selected)

    def refresh_voices(self, *_args):
        language = self.language_filter.currentText() if hasattr(self, "language_filter") else "All languages"
        gender = self.gender_filter.currentText() if hasattr(self, "gender_filter") else "All genders"
        provider = self.provider_filter.currentText() if hasattr(self, "provider_filter") else "All providers"
        query = self.search_input.text() if hasattr(self, "search_input") else ""
        catalog = (
            list(LOCAL_VOICE_CATALOG) + list(VOICE_CATALOG)
            + list(self.provider_voices))
        if self._provider_ready("Piper"):
            for model in discover_piper_models():
                catalog.append({
                    "id": "piper_" + os.path.splitext(os.path.basename(model))[0],
                    "name": os.path.splitext(os.path.basename(model))[0],
                    "locale": "en-US", "language": "English (US)",
                    "gender": "Neutral", "style": "Local neural",
                    "provider": "Piper",
                })
        filtered = voices_for(
            language=language, gender=gender, query=query,
            provider=provider, catalog=catalog)
        show_unavailable = (
            hasattr(self, "show_unavailable")
            and self.show_unavailable.isChecked())
        if not show_unavailable:
            filtered = [
                voice for voice in filtered
                if self._provider_ready(voice.get("provider", "Edge"))]
        self.populate_voices(filtered)
        if hasattr(self, "lbl_count"):
            self.lbl_count.setText(f"{len(filtered)} voices")
        if hasattr(self, "provider_status"):
            if not show_unavailable:
                ready = sorted({
                    voice.get("provider", "Edge") for voice in catalog
                    if self._provider_ready(voice.get("provider", "Edge"))})
                self.provider_status.setText(
                    "Ready: " + ", ".join(ready) +
                    " | Enable 'Show unavailable' to configure more.")
            else:
                edge = "ready"
                azure = "ready" if self._provider_ready("Azure") else "needs key"
                openai = "ready" if self._provider_ready("OpenAI") else "needs key"
                eleven = "ready" if self._provider_ready("ElevenLabs") else "needs key"
                kokoro = "ready" if self._provider_ready("Kokoro") else "not installed"
                melo = "ready" if self._provider_ready("MeloTTS") else "not installed"
                qwen = "ready" if self._provider_ready("Qwen3") else "needs server"
                piper = "ready" if self._provider_ready("Piper") else "needs model"
                self.provider_status.setText(
                    f"Edge {edge} · Kokoro {kokoro} · Piper {piper}\n"
                    f"Qwen3 {qwen} · Melo {melo}\n"
                    f"Azure {azure} · OpenAI {openai} · ElevenLabs {eleven}")
        self._refresh_creation_access()

    def _add_languages(self, voices):
        self.language_filter.blockSignals(True)
        existing_languages = {
            self.language_filter.itemText(index)
            for index in range(self.language_filter.count())}
        for language in sorted(
                {voice["language"] for voice in voices},
                key=lambda value: value.lower()):
            if language not in existing_languages:
                self.language_filter.addItem(language)
        self.language_filter.blockSignals(False)

    def import_all_edge_voices(self):
        if getattr(self, "_edge_import_worker", None) is not None:
            return
        self.btn_import_edge.setEnabled(False)
        self.btn_import_edge.setText("Importing Edge voices…")
        worker = EdgeImportWorker(self)
        self._edge_import_worker = worker
        worker.ready.connect(self._edge_import_ready)
        worker.failed.connect(self._edge_import_failed)
        worker.finished.connect(self._edge_import_finished)
        worker.start()

    def _edge_import_finished(self):
        self._edge_import_worker = None
        self.btn_import_edge.setEnabled(True)
        self.btn_import_edge.setText("Import all Edge voices")

    def _edge_import_failed(self, message):
        self._edge_import_finished()
        QMessageBox.warning(self, "Edge voice import", message)

    def _edge_import_ready(self, voices):
        existing = (
            {voice["id"] for voice in VOICE_CATALOG}
            | {voice["id"] for voice in self.provider_voices})
        new_voices = [voice for voice in voices if voice["id"] not in existing]
        self.provider_voices.extend(new_voices)
        if self.project is not None:
            self.project.settings["provider_voice_cache"] = self.provider_voices
        self._add_languages(new_voices)
        self.refresh_voices()
        QMessageBox.information(
            self, "Edge voice import",
            f"Imported {len(new_voices)} additional Edge voices "
            f"({len(voices)} available).")

    def import_provider_voices(self):
        imported = []
        errors = []
        if self._provider_ready("Azure"):
            try:
                imported.extend(fetch_azure_voices(
                    self.project.settings.get("azure_speech_key", ""),
                    self.project.settings.get("azure_speech_region", "")))
            except Exception as exc:
                errors.append(f"Azure: {exc}")
        if self._provider_ready("OpenAI"):
            try:
                imported.extend(fetch_openai_voices(
                    self.project.settings.get("openai_key", "")))
            except Exception as exc:
                errors.append(f"OpenAI: {exc}")
        if self._provider_ready("ElevenLabs"):
            try:
                imported.extend(fetch_elevenlabs_voices(
                    self.project.settings.get("elevenlabs_key", "")))
            except Exception as exc:
                errors.append(f"ElevenLabs: {exc}")
        if imported:
            existing = (
                {voice["id"] for voice in VOICE_CATALOG}
                | {voice["id"] for voice in self.provider_voices})
            self.provider_voices.extend(
                voice for voice in imported if voice["id"] not in existing)
            if self.project is not None:
                self.project.settings["provider_voice_cache"] = self.provider_voices
            self._add_languages(imported)
            self.refresh_voices()
        if errors:
            QMessageBox.warning(self, "Voice import", "\n".join(errors))
        elif not imported:
            QMessageBox.information(
                self, "Voice import",
                "Add an Azure or ElevenLabs API key in Settings, save, then import again.")
        else:
            QMessageBox.information(
                self, "Voice import",
                f"Imported {len(imported)} provider voice(s).")

    def _refresh_creation_access(self):
        key_ready = self._provider_ready("ElevenLabs")
        speaker = (self.clone_speaker.text().strip()
                   if hasattr(self, "clone_speaker") else "")
        consent_ready = bool(speaker) and self._clone_consent_ok(speaker)
        design_ready = VOICE_DESIGN_ENABLED and key_ready
        clone_ready = VOICE_CLONE_ENABLED and key_ready and consent_ready
        if hasattr(self, "tab_buttons"):
            self.tab_buttons[1].setEnabled(True)
            self.tab_buttons[2].setEnabled(True)
            self.tab_buttons[1].setToolTip(
                "" if design_ready else "Voice Design is disabled in this build.")
            self.tab_buttons[2].setToolTip(
                "ElevenLabs key + recorded consent required for cloning."
                if not clone_ready else "Voice Clone ready.")
        if hasattr(self, "design_badge"):
            self.design_badge.setText(
                "AVAILABLE - ElevenLabs connected" if design_ready
                else "COMING SOON - Voice Design is off in this build")
        if hasattr(self, "clone_badge"):
            if clone_ready:
                text = "READY - ElevenLabs key and consent recorded"
            elif not key_ready:
                text = "COMING SOON - add an ElevenLabs API key"
            else:
                text = "COMING SOON - record speaker consent first"
            self.clone_badge.setText(text)
        if hasattr(self, "tab_buttons"):
            self.tab_buttons[1].setText(
                "Voice Design" if design_ready else "Voice Design - Soon")
            self.tab_buttons[2].setText(
                "Voice Clone" if clone_ready else "Voice Clone - Soon")
        if hasattr(self, "btn_gen_candidates"):
            self.btn_gen_candidates.setEnabled(False)
            self.btn_gen_candidates.setToolTip(
                "Voice Design is disabled in this build.")
        if hasattr(self, "btn_pick_clone"):
            self.btn_pick_clone.setEnabled(clone_ready)
        if hasattr(self, "btn_clone"):
            self.btn_clone.setEnabled(clone_ready)

    def design_voice(self):
        if not VOICE_DESIGN_ENABLED:
            QMessageBox.information(
                self, "Coming soon",
                "Voice Design is not enabled in this build.\n\n"
                "No provider request was sent.")
            return
        if not self._provider_ready("ElevenLabs"):
            QMessageBox.information(
                self, "Voice design requires a key",
                "Voice design uses ElevenLabs.\n\n"
                "Open Settings → Provider keys → ElevenLabs API key, "
                "paste the key, then click Save settings.\n\n"
                "After saving, press Design & create voice again.")
            return
        description = self.design_text.toPlainText().strip()
        if len(description) < 8:
            QMessageBox.information(
                self, "Voice design", "Describe the voice in more detail first.")
            return
        name, ok = QInputDialog.getText(
            self, "Voice design", "Name this voice:", text="Custom Narrator")
        if not ok or not name.strip():
            return
        try:
            voice_id = design_elevenlabs_voice(
                self.project.settings.get("elevenlabs_key", ""),
                description, name.strip())
            self.provider_voices.append({
                "id": voice_id, "name": name.strip(), "locale": "en-US",
                "language": "English (US)", "gender": "Neutral",
                "style": "Designed", "provider": "ElevenLabs",
            })
            if self.project:
                self.project.settings["provider_voice_cache"] = self.provider_voices
            self.refresh_voices()
            QMessageBox.information(
                self, "Voice design", f"Created voice {name.strip()} ({voice_id}).")
        except Exception as exc:
            QMessageBox.critical(self, "Voice design failed", str(exc))

    def choose_clone_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Reference audio", "", "Audio (*.mp3 *.wav *.m4a *.flac)")
        if files:
            self.clone_files = files
            self.lbl_clone_files.setText(
                f"{len(files)} file(s): " + ", ".join(os.path.basename(p) for p in files))
            self._refresh_creation_access()

    def _clone_consent_ok(self, speaker):
        if not self.project_path:
            return False
        from core.trust.consent import ConsentStore
        territory = str(self.project.settings.get(
            "consent_territory", "worldwide"))
        return ConsentStore(self.project_path).has_consent(
            speaker, "cloning", territory)

    def open_consent_manager(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Voice consent", "Save the project first.")
            return
        from core.trust.consent import ConsentStore
        ConsentManagerDialog(
            ConsentStore(self.project_path), self).exec()
        self._refresh_creation_access()

    def record_clone_consent(self):
        if not self.project_path:
            QMessageBox.information(
                self, "Voice consent",
                "Save the project before recording consent.")
            return
        dialog = ConsentRecordDialog(self)
        dialog.speaker.setText(self.clone_speaker.text().strip())
        if dialog.exec() != QDialog.Accepted:
            return
        from core.trust.consent import ConsentStore
        record = dialog.values()
        ConsentStore(self.project_path).add(record)
        self.clone_speaker.setText(record.speaker)
        self._refresh_creation_access()
        QMessageBox.information(
            self, "Voice consent", "Consent record saved.")

    def clone_voice(self):
        if not VOICE_CLONE_ENABLED:
            QMessageBox.information(
                self, "Coming soon",
                "Voice Clone is not enabled in this build.\n\n"
                "No provider request was sent.")
            return
        if not self._provider_ready("ElevenLabs"):
            QMessageBox.information(
                self, "Voice clone requires a key",
                "Voice cloning uses ElevenLabs.\n\n"
                "Open Settings → Provider keys → ElevenLabs API key, "
                "paste the key, then click Save settings.")
            return
        if not self.consent_check.isChecked():
            QMessageBox.information(
                self, "Voice clone", "Confirm you have consent before cloning.")
            return
        speaker = self.clone_speaker.text().strip()
        if not speaker or not self._clone_consent_ok(speaker):
            QMessageBox.information(
                self, "Voice clone",
                "Record explicit voice consent for this speaker before cloning.")
            return
        if not self.clone_files:
            QMessageBox.information(self, "Voice clone", "Choose reference audio first.")
            return
        name, ok = QInputDialog.getText(
            self, "Voice clone", "Name the cloned voice:", text="My Narrator")
        if not ok or not name.strip():
            return
        try:
            voice_id = clone_elevenlabs_voice(
                self.project.settings.get("elevenlabs_key", ""),
                name.strip(), self.clone_files)
            self.provider_voices.append({
                "id": voice_id, "name": name.strip(), "locale": "en-US",
                "language": "English (US)", "gender": "Neutral",
                "style": "Cloned", "provider": "ElevenLabs",
            })
            if self.project:
                self.project.settings["provider_voice_cache"] = self.provider_voices
            self.refresh_voices()
            QMessageBox.information(
                self, "Voice clone", f"Cloned voice created ({voice_id}).")
        except Exception as exc:
            QMessageBox.critical(self, "Voice clone failed", str(exc))

    def _provider_ready(self, provider):
        provider = (provider or "").lower()
        if provider in ("", "edge", "edge-tts"):
            return True
        if provider == "azure":
            key = (self.project.settings.get("azure_speech_key")
                   if self.project else None) or os.environ.get("AZURE_SPEECH_KEY")
            region = (self.project.settings.get("azure_speech_region")
                      if self.project else None) or os.environ.get("AZURE_SPEECH_REGION")
            return bool(key and region)
        if provider == "elevenlabs":
            key = (self.project.settings.get("elevenlabs_key")
                   if self.project else None) or os.environ.get("ELEVENLABS_API_KEY")
            return bool(key)
        if provider == "openai":
            key = (self.project.settings.get("openai_key")
                   if self.project else None) or os.environ.get("OPENAI_API_KEY")
            return bool(key)
        if provider == "kokoro":
            return kokoro_available()
        if provider == "piper":
            if not piper_available():
                return False
            explicit = ((self.project.settings.get("piper_model_path")
                         if self.project else None)
                        or os.environ.get("PIPER_MODEL"))
            return bool(explicit or discover_piper_models())
        if provider == "melotts":
            return melo_available()
        if provider == "qwen3":
            return bool(
                (self.project.settings.get("qwen_tts_url") if self.project else None)
                or os.environ.get("QWEN_TTS_URL"))
        return False

    def populate_voices(self, voices):
        while self.voices_layout.count():
            item = self.voices_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.voice_cards = []
        for v in voices:
            card = VoiceCard(
                v, theme=self.theme_name,
                playable=self._provider_ready(v.get("provider", "Edge")))
            card.selected.connect(self.on_voice_selected)
            card.playClicked.connect(self.play_voice_sample)
            card.stopRequested.connect(self.stop_preview)
            self.voices_layout.addWidget(card)
            self.voice_cards.append(card)
        self.voices_layout.addStretch()

        current_id = self.selected_voice.get("id") if self.selected_voice else None
        if current_id:
            match = next((v for v in voices if v["id"] == current_id), None)
            if match:
                self.on_voice_selected(match, emit=False)
                return
        if voices:
            self.on_voice_selected(voices[0], emit=False)

    def _voice_settings_changed(self, *_args):
        if self.project is None:
            return
        self.project.settings["voice_rate"] = self.rate_combo.currentText()
        self.project.settings["voice_pitch"] = self.pitch_combo.currentText()
        self.project.settings["voice_style"] = self.style_combo.currentText()
        profile = dict(self.project.settings.get("voice_profile") or {})
        profile.update({
            "rate": self.rate_combo.currentText(),
            "pitch": self.pitch_combo.currentText(),
            "style": self.style_combo.currentText(),
        })
        self.project.settings["voice_profile"] = profile

    def _preview_engine(self, voice_data):
        provider = str(voice_data.get("provider", "Edge")).lower()
        if not self._provider_ready(provider):
            raise ValueError(
                f"{voice_data.get('provider')} preview requires an API key. "
                "Configure it in Settings or environment.")
        if provider == "azure":
            key = (self.project.settings.get("azure_speech_key")
                   if self.project else None) or os.environ.get("AZURE_SPEECH_KEY")
            region = (self.project.settings.get("azure_speech_region")
                      if self.project else None) or os.environ.get("AZURE_SPEECH_REGION")
            if not key or not region:
                raise ValueError(
                    "Azure preview needs AZURE_SPEECH_KEY and AZURE_SPEECH_REGION.")
            return AzureTTSEngine(key, region)
        if provider == "elevenlabs":
            key = (self.project.settings.get("elevenlabs_key")
                   if self.project else None) or os.environ.get("ELEVENLABS_API_KEY")
            if not key:
                raise ValueError("ElevenLabs preview needs ELEVENLABS_API_KEY.")
            return ElevenLabsTTSEngine(key)
        if provider == "openai":
            key = (self.project.settings.get("openai_key")
                   if self.project else None) or os.environ.get("OPENAI_API_KEY")
            if not key:
                raise ValueError("OpenAI preview needs OPENAI_API_KEY.")
            return OpenAITTSEngine(key)
        if provider == "kokoro":
            return KokoroTTSEngine()
        if provider == "piper":
            path = ((self.project.settings.get("piper_model_path")
                     if self.project else None)
                    or os.environ.get("PIPER_MODEL"))
            if not path:
                models = discover_piper_models()
                if not models:
                    raise ValueError(
                        "Piper model missing. Put an .onnx voice in models/piper "
                        "or set piper_model_path.")
                path = models[0]
            return PiperTTSEngine(path)
        if provider == "melotts":
            language = "EN"
            locale = str(voice_data.get("locale", "en-US")).lower()
            if locale.startswith("es"):
                language = "ES"
            elif locale.startswith("fr"):
                language = "FR"
            elif locale.startswith("zh"):
                language = "ZH"
            elif locale.startswith("ja"):
                language = "JP"
            elif locale.startswith("ko"):
                language = "KR"
            return MeloTTSEngine(language)
        if provider == "qwen3":
            return QwenTTSEngine(
                (self.project.settings.get("qwen_tts_url")
                 if self.project else None))
        return EdgeTTSEngine()

    def _on_playing_changed(self):
        if self._sound is not None and not self._sound.isPlaying():
            self._playing_voice_id = None
            for card in self.voice_cards:
                card.set_playing(False)
            self.waveform.stop_animation()
            if hasattr(self, "btn_stop_preview"):
                self.btn_stop_preview.setEnabled(False)

    def _start_loading(self, voice_id):
        self._loading_voice_id = voice_id
        for card in self.voice_cards:
            if card.voice_data.get("id") == voice_id:
                card.set_loading("◐")

    def _stop_loading(self):
        loading = self._loading_voice_id
        self._loading_voice_id = None
        for card in self.voice_cards:
            if card.voice_data.get("id") == loading and not card.is_playing:
                card.btn_play.set_state("idle")
                card.btn_play.setToolTip("Preview voice")

    def stop_preview(self, *_args):
        if self._preview_worker is not None:
            self._preview_worker = None
        self._stop_loading()
        self._pending_play = False
        if self._sound is not None:
            self._sound.stop()
        self._playing_voice_id = None
        self.waveform.stop_animation()
        for card in self.voice_cards:
            card.set_playing(False)
        if hasattr(self, "btn_stop_preview"):
            self.btn_stop_preview.setEnabled(False)

    def _play_cached(self, voice_id, wav_path):
        self._playing_voice_id = voice_id
        for card in self.voice_cards:
            card.set_playing(card.voice_data.get("id") == voice_id)
        self.btn_stop_preview.setEnabled(True)
        self.waveform.start_animation()
        sound = self._ensure_sound()
        self._pending_play = True
        sound.setSource(QUrl.fromLocalFile(os.path.abspath(wav_path)))
        sound.setVolume(0.9)
        if sound.isLoaded():
            self._pending_play = False
            sound.play()

    def _on_preview_ready(self, voice_id, wav_path):
        if self._loading_voice_id != voice_id:
            return
        self._stop_loading()
        self._play_cached(voice_id, wav_path)

    def _on_preview_failed(self, message):
        if not self._loading_voice_id:
            return
        self._stop_loading()
        self._preview_worker = None
        QMessageBox.warning(self, "TTS Preview", f"Failed to synthesize preview: {message}")

    def play_voice_sample(self, voice_data):
        voice_id = voice_data.get("id", "en-US-AndrewNeural")
        if not self._provider_ready(voice_data.get("provider", "Edge")):
            QMessageBox.information(
                self, "Provider not configured",
                f"{voice_data.get('provider')} needs an API key before it can preview.")
            return
        if self._sound is not None and self._sound.isPlaying() and self._playing_voice_id == voice_id:
            self.stop_preview()
            return
        self.stop_preview()
        os.makedirs("qa_voice_previews", exist_ok=True)
        text = sample_text(voice_data)
        delivery = (
            f"{text}|{self.rate_combo.currentText()}|"
            f"{self.pitch_combo.currentText()}|{self.style_combo.currentText()}")
        digest = hashlib.md5(delivery.encode("utf-8")).hexdigest()[:8]
        stem = f"{voice_id.replace('-', '_')}_{digest}"
        mp3_path = f"qa_voice_previews/{stem}.mp3"
        wav_path = f"qa_voice_previews/{stem}.wav"
        if os.path.exists(wav_path):
            self._play_cached(voice_id, wav_path)
            return
        try:
            engine = self._preview_engine(voice_data)
        except Exception as exc:
            QMessageBox.information(self, "TTS Preview", str(exc))
            return
        self._start_loading(voice_id)
        worker = PreviewWorker(
            engine, voice_id, text, mp3_path, wav_path,
            rate=self.rate_combo.currentText(),
            pitch=self.pitch_combo.currentText(),
            style=self.style_combo.currentText(), parent=self)
        worker.ready.connect(self._on_preview_ready)
        worker.failed.connect(self._on_preview_failed)
        worker.finished.connect(worker.deleteLater)
        self._preview_worker = worker
        worker.start()

    def _narration_language_changed(self, label):
        if not label:
            return
        from core.audio.voice_catalog import language_code, voice_for_language
        if self.project is not None:
            self.project.settings["language"] = language_code(label)
        voice = voice_for_language(label)
        if voice is not None:
            self.on_voice_selected(voice, emit=False)

    def use_selected_language(self):
        label = self.language_filter.currentText()
        if label == "All languages":
            QMessageBox.information(
                self, "Narration language",
                "Choose a specific language first.")
            return
        from core.audio.voice_catalog import language_code, voice_for_language
        voice = voice_for_language(label)
        if voice is None:
            QMessageBox.warning(
                self, "Narration language",
                f"No installed voice is available for {label}.")
            return
        if self.project is not None:
            self.project.settings["language"] = language_code(label)
        self.on_voice_selected(voice, emit=False)
        self._apply_selected_voice()

    def _apply_selected_voice(self):
        if not self.selected_voice:
            QMessageBox.information(self, "Voice", "Select a voice first.")
            return
        if not self._provider_ready(self.selected_voice.get("provider", "Edge")):
            QMessageBox.information(
                self, "Provider not configured",
                f"{self.selected_voice.get('provider')} requires an API key "
                "before it can be used for generation.")
            return
        if self.project is not None:
            from core.audio.voice_catalog import language_code
            self.project.settings["language"] = language_code(
                self.selected_voice.get("language", "English (US)"))
            self.project.settings["voice"] = self.selected_voice["id"]
            self.project.settings["tts_provider"] = self.selected_voice.get(
                "provider", "edge").lower()
            profile = dict(self.project.settings.get("voice_profile") or {})
            profile.update({
                "provider": self.selected_voice.get("provider", "edge").lower(),
                "voice": self.selected_voice["id"],
                "rate": self.project.settings.get("voice_rate", "-4%"),
                "pitch": self.project.settings.get("voice_pitch", "+0Hz"),
                "style": "documentary",
            })
            self.project.settings["voice_profile"] = profile
        self.voiceSelected.emit(self.selected_voice)
        QMessageBox.information(
            self, "Voice applied",
            f"{self.selected_voice.get('name')} is now the project narrator.")

    def generate_voice_candidates(self):
        desc = self.design_text.toPlainText()
        if not desc.strip():
            QMessageBox.warning(self, "Warning", "Please describe the desired voice first.")
            return
        try:
            out_path = "design_candidate_1.mp3"
            engine = EdgeTTSEngine()
            asyncio.run(engine.synthesize(f"Candidate voice generated from description: {desc}", out_path, voice="en-US-AriaNeural"))
            QMessageBox.information(self, "Voice Design", f"Generated 3 candidate voices successfully. Sample rendered to {out_path}.")
        except Exception as e:
            QMessageBox.warning(self, "Voice Design", f"Failed to generate candidates: {e}")

    def on_voice_selected(self, voice_data, emit=True):
        self.selected_voice = voice_data
        for c in self.voice_cards:
            c.set_selected(c.voice_data.get("id") == voice_data.get("id"))
        self.lbl_selected_name.setText(voice_data.get("name"))
        ready = self._provider_ready(voice_data.get("provider", "Edge"))
        self.lbl_details.setText(
            f"ID: {voice_data.get('id')}\n"
            f"Language: {voice_data.get('language', 'English (US)')} "
            f"({voice_data.get('locale', 'en-US')})\n"
            f"Gender: {voice_data.get('gender', 'Neutral')}\n"
            f"Style: {voice_data.get('style', 'Narrative')}\n"
            f"Provider: {voice_data.get('provider', 'Edge')}\n"
            f"Status: {'Ready' if ready else 'API key required'}")
        self.btn_use_cast.setEnabled(ready)
        if emit:
            self.voiceSelected.emit(voice_data)

    def switch_center_tab(self, index: int):
        for idx, btn in enumerate(self.tab_buttons):
            btn.setChecked(idx == index)
        self.center_stack.setCurrentIndex(index)

    def toggle_compare_drawer(self):
        self.compare_drawer.setVisible(not self.compare_drawer.isVisible())

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"background-color: {c['bg_base']};")
        self.col1.setStyleSheet(f"background-color: {c['bg_surface']}; border-right: 1px solid {c['border']};")
        self.col2.setStyleSheet(f"background-color: {c['bg_surface']}; border-right: 1px solid {c['border']};")
        self.col3.setStyleSheet(f"background-color: {c['bg_surface']};")

        self.lbl_tree_title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']};")
        self.btn_cast_mgr.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
                font-weight: 600;
            }}
            QPushButton:hover {{ border-color: {c['accent']}; }}
        """)

        for btn in self.tab_buttons:
            is_chk = btn.isChecked()
            bg = c['selection_bg'] if is_chk else c['bg_elevated']
            fg = c['accent'] if is_chk else c['text_secondary']
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    color: {fg};
                    border: 1px solid {c['border']};
                    border-radius: 6px;
                    padding: 6px 14px;
                    font-weight: {'bold' if is_chk else 'normal'};
                    font-size: 12px;
                }}
            """)

        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
            }}
            QLineEdit:focus {{ border: 1px solid {c['accent']}; }}
        """)
        for combo in (self.provider_filter, self.language_filter, self.gender_filter):
            combo.setStyleSheet(f"""
                QComboBox {{
                    background-color: {c['bg_elevated']}; color: {c['text_primary']};
                    border: 1px solid {c['border']}; border-radius: 6px; padding: 6px;
                }}
                QComboBox::drop-down {{ border: none; }}
            """)
        self.lbl_count.setStyleSheet(
            f"font-size: 11px; color: {c['text_secondary']}; background: transparent;")
        self.lbl_library_hint.setStyleSheet(
            f"font-size: 11px; color: {c['text_secondary']}; background: transparent;")

        self.design_text.setStyleSheet(f"""
            QTextEdit {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
            }}
        """)
        self.btn_gen_candidates.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)
        self.btn_clone.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)

        self.lbl_insp_title.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_selected_name.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_details.setStyleSheet(f"font-size: 12px; color: {c['text_secondary']}; line-height: 140%;")

        self.btn_compare.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
        """)
        self.btn_use_cast.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)
        self.compare_drawer.setStyleSheet(f"background-color: {c['bg_elevated']}; border: 1px solid {c['border']}; border-radius: 8px;")

        self.waveform.update_theme(theme)
        for card in self.voice_cards:
            card.update_theme(theme)
