"""Top Bar widget with app monogram, inline editable project name, and mode switcher."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox

class TopBar(QWidget):
    modeChanged = Signal(str)
    projectNameChanged = Signal(str)

    def __init__(self, project_name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("topBar")
        self.setFixedHeight(50)
        self.setStyleSheet("""
            QWidget#topBar {
                background-color: #181825;
                border-bottom: 1px solid #313244;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(12)

        # Left: Monogram / Title
        monogram = QLabel("🎬 Anime AI Studio")
        monogram.setStyleSheet("font-size: 14px; font-weight: bold; color: #89B4FA; background: transparent;")
        layout.addWidget(monogram)

        layout.addStretch()

        # Center: Inline editable project name
        self.name_edit = QLineEdit(project_name)
        self.name_edit.setFixedWidth(260)
        self.name_edit.setAlignment(Qt.AlignCenter)
        self.name_edit.setStyleSheet("""
            QLineEdit {
                background-color: #313244;
                color: #CDD6F4;
                border: 1px solid #45475A;
                border-radius: 6px;
                padding: 4px 8px;
                font-weight: 600;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #89B4FA;
                background-color: #1E1E2E;
            }
        """)
        self.name_edit.editingFinished.connect(lambda: self.projectNameChanged.emit(self.name_edit.text()))
        layout.addWidget(self.name_edit)

        layout.addStretch()

        # Right: Mode Switcher
        mode_lbl = QLabel("Mode:")
        mode_lbl.setStyleSheet("color: #A6ADC8; font-size: 12px; background: transparent;")
        layout.addWidget(mode_lbl)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Guided", "Pro", "Auto"])
        self.mode_combo.setCurrentText("Pro") # default Pro mode to show activity panel
        self.mode_combo.setFixedWidth(100)
        self.mode_combo.setStyleSheet("""
            QComboBox {
                background-color: #313244;
                color: #CDD6F4;
                border: 1px solid #45475A;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox::drop-down { border: none; width: 20px; }
        """)
        self.mode_combo.currentTextChanged.connect(self.modeChanged)
        layout.addWidget(self.mode_combo)

    def set_project_name(self, name: str):
        if self.name_edit.text() != name:
            self.name_edit.setText(name)
