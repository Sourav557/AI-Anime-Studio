"""Command Palette dialog for quick navigation and actions (Phase 3)."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QWidget

class CommandPalette(QDialog):
    actionSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(500, 320)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        container = QWidget()
        container.setObjectName("paletteContainer")
        container.setStyleSheet("""
            QWidget#paletteContainer {
                background-color: #1E1E2E;
                border: 1px solid #45475A;
                border-radius: 12px;
            }
        """)
        c_layout = QVBoxLayout(container)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderType = "Type a command or search..."
        self.search_input.setPlaceholderText("Type a command or search...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #313244;
                color: #CDD6F4;
                border: 1px solid #585B70;
                border-radius: 6px;
                padding: 10px;
                font-size: 14px;
            }
            QLineEdit:focus {
                border: 1px solid #89B4FA;
            }
        """)
        self.search_input.textChanged.connect(self.filter_commands)
        c_layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget {
                background-color: transparent;
                border: none;
                color: #CDD6F4;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 8px 12px;
                border-radius: 6px;
                margin-bottom: 2px;
            }
            QListWidget::item:selected {
                background-color: #313244;
                color: #89B4FA;
                font-weight: bold;
            }
        """)
        self.list_widget.itemActivated.connect(self.execute_selected)
        c_layout.addWidget(self.list_widget)

        layout.addWidget(container)

        self.commands = [
            ("Navigate to Ingest / Media", "navigate_0"),
            ("Navigate to Script & Segments", "navigate_1"),
            ("Navigate to Shorts", "navigate_2"),
            ("Navigate to Thumbnails", "navigate_3"),
            ("Navigate to SEO & Export", "navigate_4"),
            ("Navigate to Diagnostics", "navigate_5"),
            ("Navigate to Settings", "navigate_6"),
            ("Toggle Theme (Dark / Light)", "toggle_theme"),
            ("Run Preflight Diagnostics", "run_diag"),
            ("Open Outputs Directory", "open_outputs")
        ]
        self.populate_list(self.commands)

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
