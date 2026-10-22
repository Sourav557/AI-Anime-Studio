"""Top Bar widget using design system tokens for theme-aware styling."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox
from ui.theme.tokens import TOKENS

class TopBar(QWidget):
    modeChanged = Signal(str)
    projectNameChanged = Signal(str)

    def __init__(self, project_name: str, theme="dark", parent=None):
        super().__init__(parent)
        self.setObjectName("topBar")
        self.setFixedHeight(48)
        self.theme_name = theme

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(12)

        self.monogram = QLabel("🎬 Anime AI Studio")
        layout.addWidget(self.monogram)

        layout.addStretch()

        self.name_edit = QLineEdit(project_name)
        self.name_edit.setFixedWidth(240)
        self.name_edit.setAlignment(Qt.AlignCenter)
        self.name_edit.editingFinished.connect(lambda: self.projectNameChanged.emit(self.name_edit.text()))
        layout.addWidget(self.name_edit)

        layout.addStretch()

        self.mode_lbl = QLabel("Mode:")
        layout.addWidget(self.mode_lbl)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Guided", "Pro", "Auto"])
        self.mode_combo.setCurrentText("Pro")
        self.mode_combo.setFixedWidth(90)
        self.mode_combo.currentTextChanged.connect(self.modeChanged)
        layout.addWidget(self.mode_combo)

        self.update_theme(theme)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"""
            QWidget#topBar {{
                background-color: {c["bg_surface"]};
                border-bottom: 1px solid {c["border"]};
            }}
        """)
        self.monogram.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['accent']}; background: transparent;")
        self.name_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {c["bg_elevated"]};
                color: {c["text_primary"]};
                border: 1px solid {c["border"]};
                border-radius: 6px;
                padding: 4px 8px;
                font-weight: 600;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {c["accent"]};
            }}
        """)
        self.mode_lbl.setStyleSheet(f"color: {c['text_secondary']}; font-size: 11px; background: transparent;")
        self.mode_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {c["bg_elevated"]};
                color: {c["text_primary"]};
                border: 1px solid {c["border"]};
                border-radius: 6px;
                padding: 3px 6px;
                font-size: 11px;
            }}
            QComboBox::drop-down {{ border: none; width: 16px; }}
        """)

    def set_project_name(self, name: str):
        if self.name_edit.text() != name:
            self.name_edit.setText(name)
