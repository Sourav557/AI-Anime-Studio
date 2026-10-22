"""Showcase window for the design system tokens, components, and color swatches with dynamic contrast text."""
import sys
import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QProgressBar, QScrollArea, QGridLayout
)
from ui.theme.tokens import TOKENS, build_qss

class DesignSystemShowcase(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Anime AI Studio - Design System Showcase")
        self.resize(1024, 768)
        self.current_theme = "dark"
        self.init_ui()

    def init_ui(self):
        central = QWidget()
        main_layout = QVBoxLayout(central)

        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("<b>Design System Showcase</b>"))

        self.btn_toggle = QPushButton("Switch to Light Mode")
        self.btn_toggle.clicked.connect(self.toggle_theme)
        top_bar.addWidget(self.btn_toggle)
        main_layout.addLayout(top_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.content_layout = QVBoxLayout(container)
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        self.populate_content()
        self.setCentralWidget(central)

    def populate_content(self):
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        colors = TOKENS["color"][self.current_theme]

        # Section 1: Colors with dynamic contrast text
        self.content_layout.addWidget(QLabel("<h2>Color Swatches</h2>"))
        color_grid = QGridLayout()
        row, col = 0, 0
        for name, hex_val in colors.items():
            lbl = QLabel(f"{name}\n{hex_val}")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFixedSize(140, 70)

            # Calculate luminance for contrast text
            qcolor = QColor(hex_val if not hex_val.startswith("rgba") else "#888888")
            luminance = (0.299 * qcolor.red() + 0.587 * qcolor.green() + 0.114 * qcolor.blue()) / 255
            text_color = "#000000" if luminance > 0.5 else "#FFFFFF"

            lbl.setStyleSheet(f"background-color: {hex_val}; color: {text_color}; border: 1px solid #444; border-radius: 6px; font-size: 11px;")
            color_grid.addWidget(lbl, row, col)
            col += 1
            if col > 4:
                col = 0
                row += 1
        self.content_layout.addLayout(color_grid)

        # Section 2: Typography
        self.content_layout.addWidget(QLabel("<h2>Typography</h2>"))
        lbl_h1 = QLabel("Heading 1 - Inter")
        lbl_h1.setStyleSheet("font-size: 24px; font-weight: bold;")
        self.content_layout.addWidget(lbl_h1)

        lbl_body = QLabel("Body text - The quick brown fox jumps over the lazy dog.")
        self.content_layout.addWidget(lbl_body)

        # Section 3: Components & Buttons
        self.content_layout.addWidget(QLabel("<h2>Buttons</h2>"))
        btn_layout = QHBoxLayout()
        btn_std = QPushButton("Standard Button")
        btn_pri = QPushButton("Primary Action")
        btn_pri.setProperty("primary", "true")
        btn_layout.addWidget(btn_std)
        btn_layout.addWidget(btn_pri)
        self.content_layout.addLayout(btn_layout)

        # Section 4: Inputs & Progress
        self.content_layout.addWidget(QLabel("<h2>Inputs & Controls</h2>"))
        self.content_layout.addWidget(QLineEdit("Sample text input..."))

        combo = QComboBox()
        combo.addItems(["Option 1", "Option 2", "Option 3"])
        self.content_layout.addWidget(combo)

        pbar = QProgressBar()
        pbar.setValue(65)
        self.content_layout.addWidget(pbar)

        self.content_layout.addStretch()

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self.btn_toggle.setText("Switch to Dark Mode" if self.current_theme == "light" else "Switch to Light Mode")
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_qss(self.current_theme))
        self.populate_content()

def main():
    app = QApplication(sys.argv)

    font_dir = "ui/design_system/fonts"
    if os.path.exists(font_dir):
        for f in os.listdir(font_dir):
            if f.endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(font_dir, f))

    app.setFont(QFont("Inter", 10))
    app.setStyleSheet(build_qss("dark"))

    window = DesignSystemShowcase()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
