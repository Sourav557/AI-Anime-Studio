"""Create New Project dialog modelled on desktop NLE project setup flows."""
import os
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTabWidget, QTextEdit, QVBoxLayout,
    QWidget, QSizePolicy,
)

from core.templates import TEMPLATES
from core.audio.voice_catalog import VOICE_CATALOG
from ui.theme.components import build_component_qss
from ui.theme.tokens import TOKENS

_LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo.png"

TYPES = [
    ("video", "Video recap", "Anime episode or footage"),
    ("comic", "Comic recap", "Manga, manhwa or webtoon"),
    ("shorts", "Shorts", "Vertical 9:16 clips"),
]

RESOLUTIONS = [
    ((1920, 1080, "16:9"), "1920 × 1080  ·  Full HD (16:9)"),
    ((1080, 1920, "9:16"), "1080 × 1920  ·  Vertical (9:16)"),
    ((1280, 720, "16:9"), "1280 × 720  ·  HD (16:9)"),
    ((3840, 2160, "16:9"), "3840 × 2160  ·  4K UHD (16:9)"),
    ((1080, 1080, "1:1"), "1080 × 1080  ·  Square (1:1)"),
    ((1440, 1080, "4:3"), "1440 × 1080  ·  Classic (4:3)"),
]

PROVIDERS = [
    ("ollama", "Ollama (local, free)"),
    ("deepseek", "DeepSeek (bring your own key)"),
    ("openrouter", "OpenRouter (bring your own key)"),
    ("gemini", "Gemini (bring your own key)"),
    ("anthropic", "Anthropic (bring your own key)"),
    ("openai", "OpenAI (bring your own key)"),
    ("omniroute", "OmniRoute (OpenAI-compatible)"),
    ("native", "Native offline director (Assemble only)"),
    ("mock", "Mock provider (testing only)"),
]

VOICES = [
    (voice["id"], f"{voice['name']} · {voice['language']} · {voice['style']}")
    for voice in VOICE_CATALOG
]

LANGUAGES = [
    ("en", "English"), ("es", "Spanish"), ("fr", "French"),
    ("de", "German"), ("hi", "Hindi"), ("ja", "Japanese"),
    ("ko", "Korean"), ("zh", "Chinese (Mandarin)"), ("pt", "Portuguese"),
    ("it", "Italian"), ("ru", "Russian"), ("ar", "Arabic"),
    ("tr", "Turkish"), ("id", "Indonesian"), ("vi", "Vietnamese"),
    ("th", "Thai"),
]

QUALITY = ["Draft (Fast Preview)", "Standard (1080p)", "High (CRF 18)"]


def _select_data(combo, value):
    """Select a combo entry whose tuple data matches value."""
    for index in range(combo.count()):
        if tuple(combo.itemData(index)) == tuple(value):
            combo.setCurrentIndex(index)
            return True
    return False


class NewProjectDialog(QDialog):
    def __init__(self, parent=None, theme="dark", default_type="video",
                 template: str | None = None, default_aspect="16:9",
                 default_mode="auto_recap"):
        super().__init__(parent)
        self.theme_name = theme
        self.template = TEMPLATES.get(template or "")
        if self.template:
            default_type = self.template["type"]
        self.default_type = default_type if default_type in {t[0] for t in TYPES} else "video"
        self.selected_aspect = default_aspect if default_aspect in (
            "16:9", "9:16", "1:1", "4:3") else "16:9"
        self.selected_mode = default_mode if default_mode in (
            "auto_recap", "shorts", "manual") else "auto_recap"
        if self.selected_mode == "shorts":
            self.selected_aspect = "9:16"
            self.default_type = "shorts"
        self._config = None
        self.setObjectName("newProjectDialog")
        self.setWindowTitle("New Project")
        self.setModal(True)
        self.setMinimumSize(900, 620)
        self.resize(920, 650)
        self._build()
        self._apply_style()
        self._type_changed()
        if self.template:
            self._apply_template()
        self._refresh_summary()

    def showEvent(self, event):
        super().showEvent(event)
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    @staticmethod
    def _default_location():
        try:
            from core.preferences import load_preferences
            folder = load_preferences().get("projects_dir") or ""
            if folder and os.path.isdir(os.path.expanduser(folder)):
                return os.path.expanduser(folder)
        except Exception:
            pass
        return os.getcwd()

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("dialogHeader")
        header.setFixedHeight(74)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(22, 0, 22, 0)
        hl.setSpacing(14)
        logo = QLabel()
        logo.setFixedSize(36, 36)
        logo.setAlignment(Qt.AlignCenter)
        pix = QPixmap(str(_LOGO))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hl.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("Create a new project")
        title.setObjectName("dialogTitle")
        subtitle = QLabel("Set the project identity, format and AI defaults before you start.")
        subtitle.setObjectName("dialogSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        hl.addLayout(titles)
        hl.addStretch()
        root.addWidget(header)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(20, 18, 20, 18)
        body_layout.setSpacing(18)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_general_tab(), "General")
        self.tabs.addTab(self._build_video_tab(), "Video")
        self.tabs.addTab(self._build_ai_tab(), "AI && Voice")
        body_layout.addWidget(self.tabs, 1)
        body_layout.addWidget(self._build_summary(), 0)
        root.addWidget(body, 1)

        footer = QFrame()
        footer.setObjectName("dialogFooter")
        footer.setFixedHeight(64)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(22, 0, 22, 0)
        fl.setSpacing(10)
        note = QLabel("All settings can be changed later in Project Settings.")
        note.setObjectName("fieldHint")
        fl.addWidget(note)
        fl.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("ghostBtn")
        cancel.clicked.connect(self.reject)
        fl.addWidget(cancel)
        self.btn_create = QPushButton("Create project")
        self.btn_create.setObjectName("primaryBtn")
        self.btn_create.setDefault(True)
        self.btn_create.clicked.connect(self.accept)
        fl.addWidget(self.btn_create)
        root.addWidget(footer)

    def _build_general_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        self.name_edit = QLineEdit("Untitled Project")
        self.name_edit.setPlaceholderText("e.g. Solo Leveling — Episode 12 recap")
        self.name_edit.textChanged.connect(self._refresh_summary)
        self._add_field(layout, "Project name", self.name_edit)

        location_row = QWidget()
        lr = QHBoxLayout(location_row)
        lr.setContentsMargins(0, 0, 0, 0)
        lr.setSpacing(8)
        self.location_edit = QLineEdit(self._default_location())
        self.location_edit.textChanged.connect(self._refresh_summary)
        browse = QPushButton("Browse...")
        browse.setObjectName("ghostBtn")
        browse.clicked.connect(self._browse_location)
        lr.addWidget(self.location_edit, 1)
        lr.addWidget(browse)
        self._add_field(layout, "Project location", location_row)

        self.path_preview = QLabel("")
        self.path_preview.setObjectName("fieldHint")
        self.path_preview.setWordWrap(True)
        layout.addWidget(self.path_preview)

        self.type_combo = QComboBox()
        for key, label, description in TYPES:
            self.type_combo.addItem(f"{label}  ·  {description}", key)
        index = self.type_combo.findData(self.default_type)
        self.type_combo.setCurrentIndex(max(0, index))
        self.type_combo.currentIndexChanged.connect(self._type_changed)
        self._add_field(layout, "Project type", self.type_combo)

        from ui.dialogs.shell_dialogs import build_mode_row
        mode_row, self.mode_cards = build_mode_row(
            self.theme_name, self.selected_mode, self._select_mode)
        self._add_field(layout, "Mode", mode_row)

        self.description_edit = QTextEdit()
        self.description_edit.setPlaceholderText("Optional notes about the series, episode or goal...")
        self.description_edit.setFixedHeight(74)
        self._add_field(layout, "Description (optional)", self.description_edit)

        self.import_check = QCheckBox("Open the media importer after creating the project")
        self.import_check.setChecked(True)
        layout.addWidget(self.import_check)
        layout.addStretch()
        return page

    def _build_video_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        from ui.dialogs.shell_dialogs import build_aspect_row
        aspect_row, self.aspect_cards = build_aspect_row(
            self.theme_name, self.selected_aspect, self._select_aspect)
        self._add_field(layout, "Aspect ratio", aspect_row)

        self.resolution_combo = QComboBox()
        for data, label in RESOLUTIONS:
            self.resolution_combo.addItem(label, data)
        self.resolution_combo.currentIndexChanged.connect(self._video_changed)
        self._add_field(layout, "Timeline resolution", self.resolution_combo)

        self.fps_combo = QComboBox()
        for fps in (24, 25, 30, 60):
            self.fps_combo.addItem(f"{fps} fps", fps)
        self.fps_combo.setCurrentIndex(1)
        self.fps_combo.currentIndexChanged.connect(self._refresh_summary)
        self._add_field(layout, "Frame rate", self.fps_combo)

        self.quality_combo = QComboBox()
        self.quality_combo.addItems(QUALITY)
        self.quality_combo.currentIndexChanged.connect(self._refresh_summary)
        self._add_field(layout, "Quality preset", self.quality_combo)

        self.aspect_label = QLabel("")
        self.aspect_label.setObjectName("pill")
        self.aspect_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        aspect_row = QWidget()
        ar = QHBoxLayout(aspect_row)
        ar.setContentsMargins(0, 0, 0, 0)
        ar.addWidget(self.aspect_label)
        ar.addStretch()
        self._add_field(layout, "Aspect ratio", aspect_row)

        output = QLabel("MP4  ·  H.264 video  ·  AAC audio")
        output.setObjectName("fieldHint")
        self._add_field(layout, "Output", output)

        note = QLabel("These settings apply to long-form renders. Shorts are always exported at 9:16.")
        note.setObjectName("fieldHint")
        note.setWordWrap(True)
        layout.addSpacing(6)
        layout.addWidget(note)
        layout.addStretch()
        return page

    def _build_ai_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        self.provider_combo = QComboBox()
        for key, label in PROVIDERS:
            self.provider_combo.addItem(label, key)
        try:
            from core.preferences import load_preferences
            _prefs = load_preferences()
            _index = self.provider_combo.findData(_prefs.get("llm"))
            if _index >= 0:
                self.provider_combo.setCurrentIndex(_index)
        except Exception:
            pass
        self.provider_combo.currentIndexChanged.connect(self._refresh_summary)
        self._add_field(layout, "LLM provider", self.provider_combo)

        self.voice_combo = QComboBox()
        for voice_id, label in VOICES:
            self.voice_combo.addItem(label, voice_id)
        self.voice_combo.currentIndexChanged.connect(self._refresh_summary)
        self._add_field(layout, "Narrator voice", self.voice_combo)

        self.language_combo = QComboBox()
        for code, label in LANGUAGES:
            self.language_combo.addItem(label, code)
        self.language_combo.currentIndexChanged.connect(self._refresh_summary)
        self.language_combo.currentIndexChanged.connect(
            self._select_voice_for_language)
        self._add_field(layout, "Narration language", self.language_combo)

        note = QLabel(
            "API keys are not stored here. Configure provider keys in Settings after "
            "the project is created. The mock provider works without a key for testing.")
        note.setObjectName("fieldHint")
        note.setWordWrap(True)
        layout.addSpacing(6)
        layout.addWidget(note)
        layout.addStretch()
        return page

    def _select_voice_for_language(self, *_args):
        code = self.language_combo.currentData()
        for index in range(self.voice_combo.count()):
            voice_id = self.voice_combo.itemData(index) or ""
            if voice_id.startswith(str(code) + "-"):
                self.voice_combo.setCurrentIndex(index)
                return

    def _build_summary(self):
        card = QFrame()
        card.setObjectName("summaryCard")
        card.setFixedWidth(252)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(8)

        label = QLabel("PROJECT SUMMARY")
        label.setObjectName("summaryTitle")
        layout.addWidget(label)
        self.sum_name = QLabel("Untitled Project")
        self.sum_name.setObjectName("summaryName")
        self.sum_name.setWordWrap(True)
        layout.addWidget(self.sum_name)
        self.sum_type = QLabel("")
        self.sum_type.setObjectName("pill")
        self.sum_type.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        layout.addWidget(self.sum_type)
        layout.addSpacing(8)

        self.sum_video = QLabel("")
        self.sum_video.setObjectName("summaryMeta")
        self.sum_video.setWordWrap(True)
        layout.addWidget(self.sum_video)
        self.sum_ai = QLabel("")
        self.sum_ai.setObjectName("summaryMeta")
        self.sum_ai.setWordWrap(True)
        layout.addWidget(self.sum_ai)
        layout.addSpacing(8)

        path_label = QLabel("PROJECT FILE")
        path_label.setObjectName("summaryTitle")
        layout.addWidget(path_label)
        self.sum_path = QLabel("")
        self.sum_path.setObjectName("fieldHint")
        self.sum_path.setWordWrap(True)
        layout.addWidget(self.sum_path)
        layout.addStretch()

        hint = QLabel("Settings remain editable in Project Settings.")
        hint.setObjectName("fieldHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    @staticmethod
    def _add_field(layout, label, widget):
        caption = QLabel(label)
        caption.setObjectName("fieldLabel")
        layout.addWidget(caption)
        layout.addWidget(widget)

    # ------------------------------------------------------------------ behavior
    def _browse_location(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose project location", self.location_edit.text())
        if folder:
            self.location_edit.setText(folder)

    def _apply_template(self):
        data = self.template
        self.name_edit.setText(data["name"])
        index = self.type_combo.findData(data["type"])
        if index >= 0:
            self.type_combo.setCurrentIndex(index)
        _select_data(self.resolution_combo, data["resolution"])
        self.selected_aspect = data["resolution"][2]
        from ui.dialogs.shell_dialogs import select_card
        select_card(getattr(self, "aspect_cards", {}),
                    self.selected_aspect)
        index = self.fps_combo.findData(data["fps"])
        if index >= 0:
            self.fps_combo.setCurrentIndex(index)
        index = self.quality_combo.findText(data["quality"])
        if index >= 0:
            self.quality_combo.setCurrentIndex(index)
        self.description_edit.setPlainText(data.get("description", ""))
        self.import_check.setChecked(True)

    def _select_aspect(self, aspect):
        self.selected_aspect = aspect
        from ui.dialogs.shell_dialogs import select_card
        select_card(getattr(self, "aspect_cards", {}), aspect)
        preset = next(
            (r for r in RESOLUTIONS if r[0][2] == aspect), None)
        if preset is not None and hasattr(self, "resolution_combo"):
            # Prefer the full-size preset for the aspect.
            candidates = [r[0] for r in RESOLUTIONS if r[0][2] == aspect]
            data = max(candidates, key=lambda d: d[0] * d[1])
            if aspect == "16:9":
                data = (1920, 1080, "16:9")
            _select_data(self.resolution_combo, data)
        self._refresh_summary()

    def _select_mode(self, mode):
        self.selected_mode = mode
        from ui.dialogs.shell_dialogs import select_card
        select_card(getattr(self, "mode_cards", {}), mode)
        if mode == "shorts":
            index = self.type_combo.findData("shorts")
            if index >= 0 and self.type_combo.currentData() != "shorts":
                self.type_combo.setCurrentIndex(index)
            self._select_aspect("9:16")
        elif self.type_combo.currentData() == "shorts":
            index = self.type_combo.findData("video")
            if index >= 0:
                self.type_combo.setCurrentIndex(index)
        self._refresh_summary()

    def _type_changed(self):
        key = self.type_combo.currentData()
        if key == "shorts":
            if self.selected_mode != "shorts":
                self._select_mode("shorts")
            else:
                self._select_aspect("9:16")
        elif hasattr(self, "resolution_combo"):
            # Keep the chosen aspect; only ensure the resolution combo
            # matches it (home may have preselected 4:3 / 1:1).
            self._select_aspect(self.selected_aspect)
        self._refresh_summary()

    def _video_changed(self):
        if hasattr(self, "resolution_combo"):
            data = self.resolution_combo.currentData()
            if data and data[2] in getattr(self, "aspect_cards", {}):
                self.selected_aspect = data[2]
                from ui.dialogs.shell_dialogs import select_card
                select_card(self.aspect_cards, data[2])
        self._refresh_summary()

    def _project_path(self):
        name = self.name_edit.text().strip() or "Untitled Project"
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".")
        if not filename:
            filename = "Untitled Project"
        location = os.path.expanduser(self.location_edit.text().strip() or os.getcwd())
        return os.path.join(os.path.abspath(location), filename + ".json")

    def _refresh_summary(self):
        if not hasattr(self, "sum_name"):
            return
        name = self.name_edit.text().strip() or "Untitled Project"
        self.sum_name.setText(name)
        key = self.type_combo.currentData()
        type_label = next((label for k, label, _ in TYPES if k == key), "Video recap")
        mode_label = {"auto_recap": "Auto Recap", "shorts": "Shorts",
                      "manual": "Manual Edit"}.get(
                          getattr(self, "selected_mode", "auto_recap"),
                          "Auto Recap")
        self.sum_type.setText(f"{type_label} - {mode_label}")

        width, height, aspect = self.resolution_combo.currentData()
        fps = self.fps_combo.currentData()
        self.aspect_label.setText(aspect)
        self.sum_video.setText(f"{width} × {height}\n{fps} fps · {aspect}\n{self.quality_combo.currentText()}")
        self.sum_ai.setText(
            f"{self.provider_combo.currentText()}\n{self.voice_combo.currentText()}\n"
            f"{self.language_combo.currentText()}")
        path = self._project_path()
        self.sum_path.setText(path)
        if hasattr(self, "path_preview"):
            self.path_preview.setText(f"Will be saved to: {path}")

    def accept(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Project name required", "Enter a name for the project before creating it.")
            self.name_edit.setFocus()
            return
        location = os.path.expanduser(self.location_edit.text().strip() or os.getcwd())
        try:
            os.makedirs(location, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Invalid location", f"Could not create the project folder:\n{exc}")
            return
        path = self._project_path()
        if os.path.exists(path):
            choice = QMessageBox.question(
                self, "Replace project?",
                f"A project file already exists at:\n{path}\n\nReplace it?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if choice != QMessageBox.Yes:
                return

        width, height, aspect = self.resolution_combo.currentData()
        project_type = self.type_combo.currentData()
        source_type = "comic" if project_type == "comic" else "anime"
        self._config = {
            "name": name,
            "path": path,
            "location": os.path.abspath(location),
            "project_type": project_type,
            "source_type": source_type,
            "import_media": self.import_check.isChecked(),
            "settings": {
                "project_type": project_type,
                "language": self.language_combo.currentData(),
                "voice": self.voice_combo.currentData(),
                "llm": self.provider_combo.currentData(),
                "quality_preset": self.quality_combo.currentText(),
                "resolution": f"{width}x{height}",
                "width": width,
                "height": height,
                "fps": self.fps_combo.currentData(),
                "aspect_ratio": aspect,
                "workflow_mode": self.selected_mode,
                "caption_mode": "auto",
                "caption_avoid_source": True,
                "frame_fill": "blur",
                "panel_crop": True,
                "director_pass": True,
                "normalize_loudness": True,
                "auto_duck": True,
                "description": self.description_edit.toPlainText().strip(),
            },
        }
        super().accept()

    def config(self):
        return self._config

    # ------------------------------------------------------------------ theme
    def _apply_style(self):
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        self.setStyleSheet(build_component_qss(self.theme_name) + f"""
            QDialog#newProjectDialog {{ background-color: {t["background"]}; }}
            QFrame#dialogHeader {{ background-color: {t["panel"]}; border-bottom: 1px solid {t["border"]}; }}
            QFrame#dialogFooter {{ background-color: {t["panel"]}; border-top: 1px solid {t["border"]}; }}
            QFrame#summaryCard {{ background-color: {t["card"]}; border: 1px solid {t["border"]}; border-radius: 10px; }}
            QLabel#dialogTitle {{ font-size: 20px; font-weight: 700; color: {t["text"]}; }}
            QLabel#dialogSubtitle {{ font-size: 11px; color: {t["muted"]}; }}
            QLabel#fieldLabel {{ font-size: 11px; font-weight: 600; color: {t["muted"]}; }}
            QLabel#fieldHint {{ font-size: 10px; color: {t["muted"]}; }}
            QLabel#summaryTitle {{ font-size: 9px; font-weight: 700; color: {t["muted"]}; letter-spacing: 1.2px; }}
            QLabel#summaryName {{ font-size: 15px; font-weight: 700; color: {t["text"]}; }}
            QLabel#summaryMeta {{ font-size: 11px; color: {t["muted"]}; }}
            QTabWidget::pane {{ border: 1px solid {t["border"]}; border-radius: 8px; background: {t["panel"]}; }}
            QTabBar::tab {{ padding: 7px 16px; }}
            QCheckBox {{ color: {t["text"]}; font-size: 11px; spacing: 8px; }}
        """)
