"""M3 shell surfaces: aspect/mode cards, Preferences, Project Settings,
Keyboard Shortcuts, missing-media Relink and resolution-mismatch prompt.

Patterns follow desktop NLE conventions; all artwork is drawn natively
from theme tokens (no external assets). No raw hex outside ui/theme.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from core.editor.relink import build_mapping
from core.editor.shell import ASPECT_PRESETS, MODE_PRESETS
from ui.theme.components import build_component_qss
from ui.theme.tokens import get_tokens


def _card_qss(theme):
    t = get_tokens(theme)
    return f"""
    QFrame#aspectCard, QFrame#modeCard {{
        background-color: {t['card']}; border: 1px solid {t['border']};
        border-radius: 10px; }}
    QFrame#aspectCard:hover, QFrame#modeCard:hover {{
        background-color: {t['card_hover']};
        border-color: {t['border_strong']}; }}
    QFrame#aspectCard[selected="true"], QFrame#modeCard[selected="true"] {{
        background-color: {t['accent_soft']};
        border: 2px solid {t['accent']}; }}
    QFrame#aspectCard:focus, QFrame#modeCard:focus {{
        border: 2px solid {t['accent_text']}; }}
    QLabel#cardAspect {{ font-size: 13px; font-weight: 700;
        color: {t['text']}; background: transparent; }}
    QLabel#cardUse {{ font-size: 10px; color: {t['muted']};
        background: transparent; }}
    QLabel#cardRes {{ font-size: 10px; color: {t['faint']};
        background: transparent; }}
    """


class _ClickCard(QFrame):
    clicked = Signal()

    def __init__(self, object_name, theme="dark"):
        super().__init__()
        self.setObjectName(object_name)
        self.theme_name = theme
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(_card_qss(theme))
        self.setProperty("selected", "false")

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def retint(self, theme):
        self.theme_name = theme
        self.setStyleSheet(_card_qss(theme))
        self.update()

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class AspectGlyph(QWidget):
    """Drawn aspect-ratio rectangle, sized to the real ratio."""

    def __init__(self, width, height, theme="dark", parent=None):
        super().__init__(parent)
        self.ratio_w, self.ratio_h = width, height
        self.theme_name = theme
        self.setFixedHeight(34)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        t = get_tokens(self.theme_name)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box_w, box_h = self.width() - 4, self.height() - 4
        scale = min(box_w / self.ratio_w, box_h / self.ratio_h)
        w, h = self.ratio_w * scale, self.ratio_h * scale
        x, y = (self.width() - w) / 2, (self.height() - h) / 2
        painter.setPen(QPen(QColor(t["accent_text"]), 2))
        painter.setBrush(QColor(t["accent_soft_strong"]))
        painter.drawRoundedRect(int(x), int(y), int(w), int(h), 3, 3)
        painter.end()


class AspectCard(_ClickCard):
    def __init__(self, preset, theme="dark", compact=False):
        super().__init__("aspectCard", theme)
        aspect, label, use_case, width, height = preset
        self.aspect = aspect
        self.setToolTip(f"{label} - {use_case} - {width} x {height}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(2)
        self.glyph = AspectGlyph(width, height, theme)
        if compact:
            self.glyph.setFixedHeight(26)
        layout.addWidget(self.glyph)
        title = QLabel(label)
        title.setObjectName("cardAspect")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        use = QLabel(use_case)
        use.setObjectName("cardUse")
        use.setAlignment(Qt.AlignCenter)
        use.setWordWrap(True)
        layout.addWidget(use)
        res = QLabel(f"{width} x {height}")
        res.setObjectName("cardRes")
        res.setAlignment(Qt.AlignCenter)
        layout.addWidget(res)

    def retint(self, theme):
        super().retint(theme)
        self.glyph.theme_name = theme
        self.glyph.update()


class ModeCard(_ClickCard):
    def __init__(self, preset, theme="dark", compact=False):
        super().__init__("modeCard", theme)
        key, label, description = preset
        self.mode = key
        self.setToolTip(description)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)
        title = QLabel(label)
        title.setObjectName("cardAspect")
        layout.addWidget(title)
        if not compact:
            desc = QLabel(description)
            desc.setObjectName("cardUse")
            desc.setWordWrap(True)
            layout.addWidget(desc)


def build_aspect_row(theme, selected, on_select, compact=False):
    """Return (widget, {aspect: AspectCard}) with single-select wiring."""
    host = QWidget()
    row = QHBoxLayout(host)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    cards = {}
    for preset in ASPECT_PRESETS:
        card = AspectCard(preset, theme, compact=compact)
        card.set_selected(preset[0] == selected)
        card.clicked.connect(
            lambda aspect=preset[0]: on_select(aspect))
        cards[preset[0]] = card
        row.addWidget(card, 1)
    return host, cards


def build_mode_row(theme, selected, on_select, compact=False):
    host = QWidget()
    row = QHBoxLayout(host)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    cards = {}
    for preset in MODE_PRESETS:
        card = ModeCard(preset, theme, compact=compact)
        card.set_selected(preset[0] == selected)
        card.clicked.connect(lambda mode=preset[0]: on_select(mode))
        cards[preset[0]] = card
        row.addWidget(card, 1)
    return host, cards


def select_card(cards, key):
    for card_key, card in cards.items():
        card.set_selected(card_key == key)


# ------------------------------------------------------------- shortcuts
# Every entry is a real binding in code (menu actions, QShortcut, or
# canvas wheel handling). Context notes call out scope where a key
# means different things on different pages.
SHORTCUTS = [
    ("File", [
        ("Ctrl+N", "New project"),
        ("Ctrl+O", "Open project"),
        ("Ctrl+S", "Save project"),
        ("Ctrl+Shift+S", "Save a copy"),
        ("Ctrl+I", "Import media"),
        ("Ctrl+Shift+I", "Import script"),
        ("Ctrl+Alt+S", "Save script edits"),
        ("Ctrl+R", "Render long video"),
        ("Ctrl+,", "Preferences"),
        ("Ctrl+Q", "Exit"),
    ]),
    ("Edit", [
        ("Ctrl+Z", "Undo"),
        ("Ctrl+Y", "Redo"),
        ("Ctrl+Shift+Z", "Redo (Assemble)"),
        ("Ctrl+X / Ctrl+C / Ctrl+V", "Cut / copy / paste"),
        ("Ctrl+A", "Select all (Assemble: all clips)"),
        ("Ctrl+D", "Duplicate clip (Assemble)"),
        ("Delete", "Delete selected clip (Assemble)"),
        ("Shift+Delete", "Ripple delete (Assemble)"),
        ("S", "Split clip at playhead (Assemble)"),
        ("Ctrl+K", "Split clip (Assemble); command palette elsewhere"),
        ("Q / W", "Ripple trim clip head / tail to playhead (Assemble)"),
        ("M", "Add marker (Assemble)"),
        ("Ctrl+Return", "Approve script (Script page)"),
    ]),
    ("Timeline", [
        ("I / O", "Set in / out point (Assemble and Source monitor)"),
        ("Alt+X", "Clear in/out range (Assemble)"),
        ("\\", "Zoom to fit sequence (Assemble)"),
        ("Shift+\\", "Zoom to selection (Assemble)"),
        ("Ctrl+Mouse wheel", "Zoom timeline to cursor"),
        ("Mouse wheel", "Scroll timeline (Shift: faster)"),
        ("Home / End", "Go to start / end (Assemble)"),
        (", / .", "Step one frame back / forward (Assemble)"),
        ("Ctrl+Alt+1-4", "Assemble workspace: Edit / Color / Audio / Delivery"),
    ]),
    ("Playback", [
        ("Space", "Play / pause (Assemble)"),
        ("J / K / L", "Reverse / stop / play (Assemble)"),
        ("F5", "Open Assemble and play"),
        ("Ctrl+Shift+R", "Full recap from episode"),
        ("Ctrl+T", "Transcribe audio"),
    ]),
    ("View", [
        ("Ctrl+1", "Media & Import page"),
        ("Ctrl+2", "Script & Segments page"),
        ("Ctrl+3", "Voice Studio page"),
        ("Ctrl+4", "Timeline (Assemble) page"),
        ("Ctrl+5", "SEO & Export page"),
        ("Ctrl+8", "Timeline (Assemble) page"),
        ("Ctrl+K", "Command palette (outside Assemble)"),
        ("F11", "Full screen"),
        ("F1", "Quick start / Assemble help"),
    ]),
]


def filter_shortcuts(query):
    """Grouped rows matching query (group, key or action text)."""
    needle = (query or "").strip().lower()
    if not needle:
        return [(group, list(rows)) for group, rows in SHORTCUTS]
    result = []
    for group, rows in SHORTCUTS:
        matched = [(key, action) for key, action in rows
                   if needle in key.lower() or needle in action.lower()
                   or needle in group.lower()]
        if matched:
            result.append((group, matched))
    return result


class _ShellDialog(QDialog):
    def __init__(self, title, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.setWindowTitle(title)
        self.setModal(True)
        t = get_tokens(theme)
        self.setStyleSheet(build_component_qss(theme) + f"""
            QDialog {{ background-color: {t['background']}; }}
            QLabel#shellTitle {{ font-size: 16px; font-weight: 700;
                color: {t['text']}; }}
            QLabel#shellHint {{ font-size: 11px; color: {t['muted']}; }}
            QLabel#fieldLabel {{ font-size: 11px; font-weight: 600;
                color: {t['muted']}; }}
            QListWidget#shellList {{ background-color: {t['panel']};
                border: 1px solid {t['border']}; border-radius: 8px;
                color: {t['text']}; font-size: 12px; }}
            QPushButton#railBtn {{ text-align: left; padding: 8px 12px;
                border: none; border-radius: 8px; color: {t['muted']};
                background: transparent; font-size: 12px; }}
            QPushButton#railBtn:hover {{ background-color: {t['card']};
                color: {t['text']}; }}
            QPushButton#railBtn:checked {{
                background-color: {t['accent_soft']}; color: {t['text']};
                font-weight: 700; }}
            QScrollArea#shellScroll, QWidget#shellPage {{
                background-color: {t['background']}; border: none; }}
            QSpinBox {{ min-height: 34px; }}
        """ + _card_qss(theme))

    @staticmethod
    def _field(layout, label, widget, hint=None):
        caption = QLabel(label)
        caption.setObjectName("fieldLabel")
        layout.addWidget(caption)
        layout.addWidget(widget)
        if hint:
            note = QLabel(hint)
            note.setObjectName("shellHint")
            note.setWordWrap(True)
            layout.addWidget(note)

    def _footer(self, layout, primary_text, primary_slot,
                secondary_text="Cancel", secondary_slot=None):
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        if secondary_text is None:
            primary = QPushButton(primary_text)
            primary.setObjectName("primaryBtn")
            primary.setDefault(True)
            primary.clicked.connect(primary_slot)
            row.addWidget(primary)
            layout.addLayout(row)
            return primary
        secondary = QPushButton(secondary_text)
        secondary.setObjectName("ghostBtn")
        secondary.clicked.connect(secondary_slot or self.reject)
        row.addWidget(secondary)
        primary = QPushButton(primary_text)
        primary.setObjectName("primaryBtn")
        primary.setDefault(True)
        primary.clicked.connect(primary_slot)
        row.addWidget(primary)
        layout.addLayout(row)
        return primary


class ShortcutsDialog(_ShellDialog):
    def __init__(self, theme="dark", parent=None):
        super().__init__("Keyboard Shortcuts", theme, parent)
        self.resize(640, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        title = QLabel("Keyboard Shortcuts")
        title.setObjectName("shellTitle")
        layout.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search shortcuts...")
        self.search.textChanged.connect(self._render)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("shellList")
        layout.addWidget(self.list, 1)
        self._footer(layout, "Close", self.accept, secondary_text=None)
        self._render("")

    def _render(self, query):
        self.list.clear()
        for group, rows in filter_shortcuts(query):
            header = QListWidgetItem(group.upper())
            header.setFlags(Qt.NoItemFlags)
            self.list.addItem(header)
            for key, action in rows:
                self.list.addItem(QListWidgetItem(f"{key}    {action}"))
        if self.list.count() == 0:
            self.list.addItem(QListWidgetItem("No shortcuts match."))


class ProjectSettingsDialog(_ShellDialog):
    """Aspect / resolution / frame rate for the current project."""

    RESOLUTIONS = [(1920, 1080), (1280, 720), (3840, 2160),
                   (1080, 1920), (720, 1280), (1080, 1080),
                   (1440, 1080), (960, 720)]

    def __init__(self, settings, theme="dark", parent=None):
        super().__init__("Project Settings", theme, parent)
        self.settings = dict(settings or {})
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        title = QLabel("Project Settings")
        title.setObjectName("shellTitle")
        layout.addWidget(title)
        hint = QLabel("Applies to the timeline canvas and render defaults "
                      "for this project.")
        hint.setObjectName("shellHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._aspect = self.settings.get("aspect_ratio", "16:9")
        if self._aspect not in {p[0] for p in ASPECT_PRESETS}:
            self._aspect = "16:9"
        caption = QLabel("Aspect ratio")
        caption.setObjectName("fieldLabel")
        layout.addWidget(caption)
        row, self.aspect_cards = build_aspect_row(
            theme, self._aspect, self._select_aspect)
        layout.addWidget(row)

        self.resolution = QComboBox()
        current = (int(self.settings.get("width", 1920)),
                   int(self.settings.get("height", 1080)))
        options = list(self.RESOLUTIONS)
        if current not in options:
            options.insert(0, current)
        for width, height in options:
            self.resolution.addItem(f"{width} x {height}", (width, height))
        index = self.resolution.findData(current)
        self.resolution.setCurrentIndex(max(0, index))
        self._field(layout, "Resolution", self.resolution)

        self.fps = QComboBox()
        for value in (24, 25, 30, 60):
            self.fps.addItem(f"{value} fps", value)
        index = self.fps.findData(int(self.settings.get("fps", 30) or 30))
        self.fps.setCurrentIndex(max(0, index))
        self._field(layout, "Frame rate", self.fps)

        self.quality = QComboBox()
        self.quality.addItems(["Draft (Fast Preview)",
                               "Standard (1080p)", "High (CRF 18)"])
        self.quality.setCurrentText(
            self.settings.get("quality_preset", "Standard (1080p)"))
        self._field(layout, "Quality preset", self.quality)

        note = QLabel("Color space is fixed to sRGB / Rec.709 by the "
                      "encoder; there is no per-project color-space "
                      "setting to change.")
        note.setObjectName("shellHint")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        self._footer(layout, "Apply", self.accept)

    def _select_aspect(self, aspect):
        self._aspect = aspect
        select_card(self.aspect_cards, aspect)
        preset = next(p for p in ASPECT_PRESETS if p[0] == aspect)
        for index in range(self.resolution.count()):
            if tuple(self.resolution.itemData(index)) == (
                    preset[3], preset[4]):
                self.resolution.setCurrentIndex(index)
                break

    def values(self):
        width, height = self.resolution.currentData()
        return {
            "aspect_ratio": self._aspect,
            "width": int(width), "height": int(height),
            "resolution": f"{int(width)}x{int(height)}",
            "fps": int(self.fps.currentData()),
            "quality_preset": self.quality.currentText(),
        }


class PreferencesDialog(_ShellDialog):
    """Left-rail preferences: General / Providers / Folders / Editing /
    Cache / Performance. Keys are returned separately for the vault."""

    SECTIONS = ("General", "Providers", "Folders", "Editing",
                "Cache", "Performance")

    def __init__(self, prefs, project_settings=None, theme="dark",
                 cache_bytes=0, parent=None):
        super().__init__("Preferences", theme, parent)
        self.prefs = dict(prefs or {})
        self.project_settings = dict(project_settings or {})
        self.cache_bytes = int(cache_bytes or 0)
        self.clear_cache_requested = False
        self.resize(820, 600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        title = QLabel("Preferences")
        title.setObjectName("shellTitle")
        layout.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(16)
        rail = QVBoxLayout()
        rail.setSpacing(4)
        self.rail_buttons = {}
        for name in self.SECTIONS:
            button = QPushButton(name)
            button.setObjectName("railBtn")
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, n=name: self.show_section(n))
            self.rail_buttons[name] = button
            rail.addWidget(button)
        rail.addStretch()
        body.addLayout(rail)

        self.stack = QStackedWidget()
        self._build_general()
        self._build_providers()
        self._build_folders()
        self._build_editing()
        self._build_cache()
        self._build_performance()
        body.addWidget(self.stack, 1)
        layout.addLayout(body, 1)
        self._footer(layout, "Save preferences", self.accept)
        self.show_section("General")

    # -- pages ---------------------------------------------------------
    def _page(self):
        scroll = QScrollArea()
        scroll.setObjectName("shellScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        page = QWidget()
        page.setObjectName("shellPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 12, 4)
        layout.setSpacing(8)
        scroll.setWidget(page)
        self.stack.addWidget(scroll)
        return layout

    def _build_general(self):
        layout = self._page()
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(self.prefs.get("theme"))))
        self._field(layout, "Appearance", self.theme_combo)
        self.startup_combo = QComboBox()
        self.startup_combo.addItem("Home screen", "home")
        self.startup_combo.addItem("Last project", "last_project")
        self.startup_combo.setCurrentIndex(max(
            0, self.startup_combo.findData(self.prefs.get("startup"))))
        self._field(layout, "On startup", self.startup_combo,
                    hint="Stored for the next launch; the app currently "
                         "always opens on Home.")
        self.recent_combo = QComboBox()
        self.recent_combo.addItem("List", "list")
        self.recent_combo.addItem("Grid", "grid")
        self.recent_combo.setCurrentIndex(max(
            0, self.recent_combo.findData(self.prefs.get("recent_view"))))
        self._field(layout, "Recent projects view", self.recent_combo)
        layout.addStretch()

    def _build_providers(self):
        layout = self._page()
        from ui.dialogs.new_project import PROVIDERS
        self.provider_combo = QComboBox()
        for key, label in PROVIDERS:
            self.provider_combo.addItem(label, key)
        current = (self.project_settings.get("llm")
                   or self.prefs.get("llm", "ollama"))
        self.provider_combo.setCurrentIndex(
            max(0, self.provider_combo.findData(current)))
        self._field(layout, "Default LLM provider", self.provider_combo,
                    hint="Ollama and Native run locally for free. Cloud "
                         "providers use your own key (BYOK).")
        self.model_edit = QLineEdit(
            self.project_settings.get("model")
            or self.prefs.get("model", ""))
        self.model_edit.setPlaceholderText("Provider default model")
        self._field(layout, "Model ID", self.model_edit)
        self.base_url_edit = QLineEdit(
            self.project_settings.get("api_base_url")
            or self.prefs.get("api_base_url", ""))
        self.base_url_edit.setPlaceholderText("http://localhost:20128/v1")
        self._field(layout, "API base URL (OpenAI-compatible)",
                    self.base_url_edit)
        self.key_edits = {}
        for key, label in (("openai_key", "OpenAI API key"),
                           ("openrouter_key", "OpenRouter API key"),
                           ("azure_speech_key", "Azure Speech key"),
                           ("elevenlabs_key", "ElevenLabs API key")):
            edit = QLineEdit(self.project_settings.get(key, ""))
            edit.setEchoMode(QLineEdit.Password)
            self.key_edits[key] = edit
            self._field(layout, label, edit)
        note = QLabel("Keys go to the OS credential vault for this "
                      "project. They are never written to the "
                      "preferences file or the project file.")
        note.setObjectName("shellHint")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def _folder_row(self, layout, label, value, hint=None):
        row = QWidget()
        inner = QHBoxLayout(row)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(8)
        edit = QLineEdit(value or "")
        browse = QPushButton("Browse...")
        browse.setObjectName("ghostBtn")

        def pick():
            folder = QFileDialog.getExistingDirectory(
                self, f"Choose {label.lower()}", edit.text())
            if folder:
                edit.setText(folder)

        browse.clicked.connect(pick)
        inner.addWidget(edit, 1)
        inner.addWidget(browse)
        self._field(layout, label, row, hint=hint)
        return edit

    def _build_folders(self):
        layout = self._page()
        self.projects_dir_edit = self._folder_row(
            layout, "Projects folder", self.prefs.get("projects_dir"),
            hint="Default location offered for new projects.")
        self.cache_dir_edit = self._folder_row(
            layout, "Cache folder", self.prefs.get("cache_dir"),
            hint="Leave empty for the app data cache folder.")
        self.models_dir_edit = self._folder_row(
            layout, "Models folder", self.prefs.get("models_dir"),
            hint="Stored as a default; individual model paths still "
                 "live in project settings.")
        layout.addStretch()

    def _build_editing(self):
        layout = self._page()
        self.snap_check = QCheckBox("Snap clips to playhead and edges")
        self.snap_check.setChecked(bool(self.prefs.get("snap_enabled", True)))
        layout.addWidget(self.snap_check)
        self.autosave_check = QCheckBox("Autosave timeline edits")
        self.autosave_check.setChecked(
            bool(self.prefs.get("autosave_enabled", True)))
        layout.addWidget(self.autosave_check)
        self.autosave_spin = QSpinBox()
        self.autosave_spin.setRange(1, 300)
        self.autosave_spin.setSuffix(" s")
        self.autosave_spin.setValue(
            int(self.prefs.get("autosave_interval_s", 1) or 1))
        self._field(layout, "Autosave interval", self.autosave_spin)
        self.mismatch_combo = QComboBox()
        self.mismatch_combo.addItem("Ask each time", "ask")
        self.mismatch_combo.addItem("Keep project settings", "keep")
        self.mismatch_combo.addItem("Match dropped media", "match")
        self.mismatch_combo.setCurrentIndex(max(
            0, self.mismatch_combo.findData(
                self.prefs.get("mismatch_action"))))
        self._field(layout, "When dropped media resolution differs",
                    self.mismatch_combo)
        layout.addStretch()

    def _build_cache(self):
        layout = self._page()
        self.cache_label = QLabel(
            f"Cache size: {self.cache_bytes / 1048576:.1f} MB")
        self.cache_label.setObjectName("shellHint")
        layout.addWidget(self.cache_label)
        self.cache_max_spin = QSpinBox()
        self.cache_max_spin.setRange(128, 65536)
        self.cache_max_spin.setSuffix(" MB")
        self.cache_max_spin.setValue(
            int(self.prefs.get("cache_max_mb", 2048) or 2048))
        self._field(layout, "Maximum cache size", self.cache_max_spin,
                    hint="Stored for now; automatic eviction is not "
                         "implemented yet, use Clear cache below.")
        clear = QPushButton("Clear cache")
        clear.setObjectName("secondaryBtn")
        clear.clicked.connect(self._request_clear)
        layout.addWidget(clear)
        layout.addStretch()

    def _request_clear(self):
        self.clear_cache_requested = True
        self.cache_label.setText("Cache will be cleared when you save.")

    def _build_performance(self):
        layout = self._page()
        self.proxy_combo = QComboBox()
        for width, label in ((360, "360p proxies"), (540, "540p proxies"),
                             (720, "720p proxies")):
            self.proxy_combo.addItem(label, width)
        current = int(self.project_settings.get(
            "proxy_width", self.prefs.get("proxy_width", 540)) or 540)
        self.proxy_combo.setCurrentIndex(
            max(0, self.proxy_combo.findData(current)))
        self._field(layout, "Preview proxy resolution", self.proxy_combo)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(0, 64)
        self.threads_spin.setSpecialValueText("Auto")
        self.threads_spin.setValue(
            int(self.prefs.get("render_threads", 0) or 0))
        self._field(layout, "Render threads", self.threads_spin,
                    hint="Stored for now; the encoder currently chooses "
                         "its own thread count.")
        layout.addStretch()

    # -- behavior ------------------------------------------------------
    def show_section(self, name):
        index = self.SECTIONS.index(name)
        self.stack.setCurrentIndex(index)
        for section, button in self.rail_buttons.items():
            button.setChecked(section == name)

    def values(self):
        """(preferences dict, provider keys dict for the vault)."""
        prefs = dict(self.prefs)
        prefs.update({
            "theme": self.theme_combo.currentData(),
            "startup": self.startup_combo.currentData(),
            "recent_view": self.recent_combo.currentData(),
            "llm": self.provider_combo.currentData(),
            "model": self.model_edit.text().strip(),
            "api_base_url": self.base_url_edit.text().strip(),
            "projects_dir": self.projects_dir_edit.text().strip(),
            "cache_dir": self.cache_dir_edit.text().strip(),
            "models_dir": self.models_dir_edit.text().strip(),
            "snap_enabled": self.snap_check.isChecked(),
            "autosave_enabled": self.autosave_check.isChecked(),
            "autosave_interval_s": self.autosave_spin.value(),
            "mismatch_action": self.mismatch_combo.currentData(),
            "cache_max_mb": self.cache_max_spin.value(),
            "proxy_width": self.proxy_combo.currentData(),
            "render_threads": self.threads_spin.value(),
        })
        keys = {key: edit.text().strip()
                for key, edit in self.key_edits.items()}
        return prefs, keys


class RelinkDialog(_ShellDialog):
    """Missing-media list with per-file and folder relink."""

    def __init__(self, missing, theme="dark", parent=None):
        super().__init__("Missing Media", theme, parent)
        self.missing = list(missing)
        self._mapping = {}
        self.resize(680, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        title = QLabel("Some media files are missing")
        title.setObjectName("shellTitle")
        layout.addWidget(title)
        hint = QLabel("Relink them to their new location, or keep them "
                      "offline and fix it later. Nothing is deleted.")
        hint.setObjectName("shellHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.list = QListWidget()
        self.list.setObjectName("shellList")
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.ElideNone)
        for path in self.missing:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, path)
            from PySide6.QtCore import QSize
            item.setSizeHint(QSize(0, 48))
            self.list.addItem(item)
            row = QLabel(f"<b>{os.path.basename(path)}</b><br>{path}")
            row.setObjectName("shellHint")
            row.setContentsMargins(10, 4, 10, 4)
            self.list.setItemWidget(item, row)
        if self.list.count():
            self.list.setCurrentRow(0)
        layout.addWidget(self.list, 1)
        self.status = QLabel(f"{len(self.missing)} file(s) offline")
        self.status.setObjectName("shellHint")
        layout.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(8)
        relink_file = QPushButton("Relink selected file...")
        relink_file.setObjectName("secondaryBtn")
        relink_file.clicked.connect(self._relink_file)
        row.addWidget(relink_file)
        relink_folder = QPushButton("Relink from folder...")
        relink_folder.setObjectName("secondaryBtn")
        relink_folder.clicked.connect(self._relink_folder)
        row.addWidget(relink_folder)
        row.addStretch()
        layout.addLayout(row)
        self._footer(layout, "Continue", self.accept,
                     secondary_text="Keep offline",
                     secondary_slot=self.reject)

    def _refresh(self):
        for index in range(self.list.count()):
            item = self.list.item(index)
            path = item.data(Qt.UserRole)
            if path in self._mapping:
                item.setText(
                    f"{os.path.basename(path)}  ->  "
                    f"{self._mapping[path]}")
        remaining = len(self.missing) - len(self._mapping)
        self.status.setText(
            f"{len(self._mapping)} relinked, {remaining} still offline")

    def _relink_file(self):
        item = self.list.currentItem()
        if item is None:
            return
        path = item.data(Qt.UserRole)
        chosen, _ = QFileDialog.getOpenFileName(
            self, f"Locate {os.path.basename(path)}",
            os.path.dirname(path), "All files (*)")
        if chosen:
            self._mapping[path] = chosen
            self._refresh()

    def _relink_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose the folder containing the missing media")
        if not folder:
            return
        self.apply_folder(folder)

    def apply_folder(self, folder):
        """Folder relink by filename (also used by tests)."""
        remaining = [p for p in self.missing if p not in self._mapping]
        self._mapping.update(build_mapping(remaining, folder))
        self._refresh()
        return dict(self._mapping)

    def mapping(self):
        return dict(self._mapping)


class MismatchDialog(_ShellDialog):
    """Keep project settings vs match dropped media."""

    def __init__(self, project_w, project_h, media_w, media_h,
                 media_fps=0.0, theme="dark", parent=None):
        super().__init__("Media Resolution Differs", theme, parent)
        self.decision = "keep"
        self.resize(520, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        title = QLabel("This media has a different resolution")
        title.setObjectName("shellTitle")
        layout.addWidget(title)
        fps_text = f" at {media_fps:.0f} fps" if media_fps else ""
        body = QLabel(
            f"Project: {project_w} x {project_h}\n"
            f"Media: {media_w} x {media_h}{fps_text}\n\n"
            "Keep the project settings and fit the media into the "
            "current canvas, or change the project to match the media?")
        body.setObjectName("shellHint")
        body.setWordWrap(True)
        layout.addWidget(body)
        self.remember = QCheckBox("Remember my choice")
        layout.addWidget(self.remember)
        layout.addStretch()
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        keep = QPushButton("Keep project settings")
        keep.setObjectName("secondaryBtn")
        keep.clicked.connect(lambda: self._choose("keep"))
        row.addWidget(keep)
        match = QPushButton("Match media")
        match.setObjectName("primaryBtn")
        match.setDefault(True)
        match.clicked.connect(lambda: self._choose("match"))
        row.addWidget(match)
        layout.addLayout(row)

    def _choose(self, decision):
        self.decision = decision
        self.accept()

    def remember_choice(self):
        return self.remember.isChecked()
