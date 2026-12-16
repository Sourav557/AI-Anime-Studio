"""Command Palette dialog for quick navigation and actions with theme-aware styling and slim scrollbar."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QWidget
from ui.theme.tokens import TOKENS

class CommandPalette(QDialog):
    actionSelected = Signal(str)

    def __init__(self, parent=None, theme="dark"):
        super().__init__(parent)
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(500, 320)
        self.theme_name = theme
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.container = QWidget()
        self.container.setObjectName("paletteContainer")
        c_layout = QVBoxLayout(self.container)
        c_layout.setContentsMargins(12, 12, 12, 12)
        c_layout.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type a command or search...")
        self.search_input.textChanged.connect(self.filter_commands)
        c_layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemActivated.connect(self.execute_selected)
        c_layout.addWidget(self.list_widget)

        layout.addWidget(self.container)

        self.commands = [
            ("New project", "file.new"),
            ("Open project", "file.open"),
            ("Save project", "file.save"),
            ("Import media", "file.import"),
            ("Undo", "edit.undo"),
            ("Redo", "edit.redo"),
            ("Go to Media & Import", "navigate_0"),
            ("Go to Script & Segments", "navigate_1"),
            ("Go to Shorts", "navigate_2"),
            ("Go to Thumbnails", "navigate_3"),
            ("Go to SEO & Export", "navigate_4"),
            ("Go to Diagnostics", "navigate_5"),
            ("Go to Settings", "navigate_6"),
            ("Go to Voice Studio", "navigate_7"),
            ("Go to Timeline", "navigate_8"),
            ("Toggle theme", "view.theme"),
            ("Show / hide activity panel", "view.activity"),
            ("Transcribe audio", "gen.transcribe"),
            ("Write narration", "gen.script"),
            ("Generate voice", "gen.voice"),
            ("Generate shorts", "gen.shorts"),
            ("Generate thumbnails", "gen.thumbs"),
            ("Generate SEO metadata", "gen.seo"),
            ("Run full pipeline", "gen.full"),
            ("Render long video", "export.video"),
            ("Open output folder", "export.open"),
            ("Project info", "project.info"),
            ("Preferences", "file.preferences"),
            ("Project settings", "project.settings"),
            ("Split clip at playhead", "edit.split"),
            ("Auto Edit", "edit.auto_edit"),
            ("Add adjustment layer", "edit.adjustment"),
            ("Create compound clip", "edit.compound"),
            ("Expand compound clip", "edit.compound_expand"),
            ("Transitions library", "tools.transitions"),
            ("Titles library", "tools.titles"),
            ("Captions library", "tools.captions"),
            ("Effects library", "tools.effects"),
            ("Audio library", "tools.audio"),
            ("Zoom timeline to fit", "view.zoom_fit"),
            ("Quick start", "help.quick"),
            ("Keyboard shortcuts", "help.shortcuts"),
        ]
        self.update_theme(self.theme_name)
        self.populate_list(self.commands)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.container.setStyleSheet(f"""
            QWidget#paletteContainer {{
                background-color: {c["bg_surface"]};
                border: 1px solid {c["border"]};
                border-radius: 12px;
            }}
        """)
        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {c["bg_elevated"]};
                color: {c["text_primary"]};
                border: 1px solid {c["border"]};
                border-radius: 6px;
                padding: 10px;
                font-size: 13px;
            }}
            QLineEdit:focus {{
                border: 1px solid {c["accent"]};
            }}
        """)
        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: transparent;
                border: none;
                color: {c["text_primary"]};
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 8px 12px;
                border-radius: 6px;
                margin-bottom: 2px;
                color: {c["text_secondary"]};
            }}
            QListWidget::item:selected {{
                background-color: {c["selection_bg"]};
                color: {c["accent"]};
                font-weight: bold;
            }}
            QListWidget::item:hover {{
                background-color: {c["bg_elevated"]};
                color: {c["text_primary"]};
            }}
            QScrollBar:vertical {{
                background: {c["bg_surface"]};
                width: 6px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {c["border"]};
                border-radius: 3px;
                min-height: 20px;
            }}
        """)

    def populate_list(self, cmds):
        self.list_widget.clear()
        for label, key in cmds:
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, key)
            self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def filter_commands(self, text):
        filtered = [c for c in self.commands if text.lower() in c[0].lower()]
        self.populate_list(filtered)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Down:
            row = self.list_widget.currentRow()
            if row < self.list_widget.count() - 1:
                self.list_widget.setCurrentRow(row + 1)
            event.accept()
        elif event.key() == Qt.Key_Up:
            row = self.list_widget.currentRow()
            if row > 0:
                self.list_widget.setCurrentRow(row - 1)
            event.accept()
        elif event.key() == Qt.Key_Return or event.key() == Qt.Key_Enter:
            self.execute_selected(self.list_widget.currentItem())
            event.accept()
        elif event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
        else:
            super().keyPressEvent(event)

    def execute_selected(self, item):
        if item:
            key = item.data(Qt.UserRole)
            self.actionSelected.emit(key)
            self.close()
