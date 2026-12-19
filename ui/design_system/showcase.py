"""Showcase window for the design system tokens, components, and color swatches with dynamic contrast text."""
import sys
import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QProgressBar, QScrollArea, QGridLayout, QSpacerItem, QSizePolicy
)
from ui.theme.tokens import TOKENS, PAINT
from ui.theme.components import build_component_qss

class DesignSystemShowcase(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Anime AI Studio - Design System Showcase")
        self.resize(1100, 850)
        self.current_theme = "dark"
        self.init_ui()

    def init_ui(self):
        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(16)
        main_layout.setContentsMargins(20, 20, 20, 20)

        top_bar = QHBoxLayout()
        title_lbl = QLabel("Design System Showcase")
        title_lbl.setStyleSheet(('font-size: 18px; font-weight: bold; color: ' + PAINT["paper"] + ';') if self.current_theme=="dark" else ('font-size: 18px; font-weight: bold; color: ' + PAINT["inset"] + ';'))
        top_bar.addWidget(title_lbl)

        top_bar.addStretch()

        self.btn_toggle = QPushButton("Switch to Light Mode")
        self.btn_toggle.setFixedWidth(160)
        self.btn_toggle.clicked.connect(self.toggle_theme)
        top_bar.addWidget(self.btn_toggle)
        main_layout.addLayout(top_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.content_layout = QVBoxLayout(container)
        self.content_layout.setSpacing(20)
        self.content_layout.setContentsMargins(10, 10, 10, 10)
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        self.populate_content()
        self.setCentralWidget(central)

    def populate_content(self):
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub_item = item.layout().takeAt(0)
                    if sub_item.widget():
                        sub_item.widget().deleteLater()

        colors = TOKENS["color"][self.current_theme]

        # Section 1: Colors with robust dynamic contrast text
        lbl_c_title = QLabel("Color Swatches (Dynamic Contrast)")
        lbl_c_title.setStyleSheet("font-size: 16px; font-weight: bold; margin-bottom: 8px;")
        self.content_layout.addWidget(lbl_c_title)

        color_grid = QGridLayout()
        color_grid.setSpacing(10)
        row, col = 0, 0
        for name, hex_val in colors.items():
            # If color has alpha like rgba(..., 0.05), parse base or fallback
            eval_hex = hex_val
            if hex_val.startswith("rgba"):
                eval_hex = PAINT["raised"] if self.current_theme == "dark" else PAINT["paper"]

            qcolor = QColor(eval_hex)
            luminance = (0.299 * qcolor.red() + 0.587 * qcolor.green() + 0.114 * qcolor.blue()) / 255
            text_color = PAINT["ink"] if luminance > 0.45 else PAINT["paper"]

            lbl = QLabel(f"{name}\n{hex_val}")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFixedSize(160, 75)
            lbl.setStyleSheet(f"background-color: {hex_val}; color: {text_color}; border: 1px solid #666; border-radius: 6px; font-size: 11px; font-weight: 600; padding: 4px;")
            color_grid.addWidget(lbl, row, col)
            col += 1
            if col > 3:
                col = 0
                row += 1
        self.content_layout.addLayout(color_grid)

        # Section 2: Typography
        lbl_t_title = QLabel("Typography Hierarchy")
        lbl_t_title.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px; margin-bottom: 8px;")
        self.content_layout.addWidget(lbl_t_title)

        lbl_h1 = QLabel("Heading 1 - Inter Bold (24px)")
        lbl_h1.setStyleSheet("font-size: 24px; font-weight: bold; margin-bottom: 4px;")
        self.content_layout.addWidget(lbl_h1)

        lbl_body = QLabel("Body text - The quick brown fox jumps over the lazy dog across professional UI components.")
        lbl_body.setStyleSheet("font-size: 13px; margin-bottom: 10px;")
        self.content_layout.addWidget(lbl_body)

        # Section 3: Buttons
        lbl_b_title = QLabel("Buttons & States")
        lbl_b_title.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px; margin-bottom: 8px;")
        self.content_layout.addWidget(lbl_b_title)

        btn_layout = QHBoxLayout()
        btn_std = QPushButton("Standard Button")
        btn_pri = QPushButton("Primary Action")
        btn_pri.setProperty("primary", "true")
        btn_dis = QPushButton("Disabled Button")
        btn_dis.setEnabled(False)
        btn_layout.addWidget(btn_std)
        btn_layout.addWidget(btn_pri)
        btn_layout.addWidget(btn_dis)
        self.content_layout.addLayout(btn_layout)

        # Section 4: Inputs & Controls
        lbl_i_title = QLabel("Inputs & Controls")
        lbl_i_title.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px; margin-bottom: 8px;")
        self.content_layout.addWidget(lbl_i_title)

        self.content_layout.addWidget(QLineEdit("Sample text input field..."))

        combo = QComboBox()
        combo.addItems(["Option 1: Standard Preset", "Option 2: High Performance", "Option 3: Ultra Quality"])
        self.content_layout.addWidget(combo)

        pbar = QProgressBar()
        pbar.setValue(72)
        self.content_layout.addWidget(pbar)

        self.content_layout.addItem(QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding))

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self.btn_toggle.setText("Switch to Dark Mode" if self.current_theme == "light" else "Switch to Light Mode")
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_component_qss(self.current_theme))
        self.populate_content()

def main():
    app = QApplication(sys.argv)
    font_dir = "ui/design_system/fonts"
    if os.path.exists(font_dir):
        for f in os.listdir(font_dir):
            if f.endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(font_dir, f))

    app.setFont(QFont("Inter", 10))
    app.setStyleSheet(build_component_qss("dark"))

    window = DesignSystemShowcase()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
