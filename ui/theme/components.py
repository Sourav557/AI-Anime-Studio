"""Enhanced QSS stylesheet generator with scoped component styling and no aggressive global spacing overrides."""

from ui.theme.tokens import TOKENS

def build_component_qss(theme: str = "dark") -> str:
    c = TOKENS["color"][theme]
    s = TOKENS["spacing"]
    r = TOKENS["radius"]
    t = TOKENS["typography"]

    return f"""
QMainWindow {{
    background-color: {c["bg_base"]};
    color: {c["text_primary"]};
    font-family: {t["sans"]};
}}
QWidget {{
    background-color: {c["bg_surface"]};
    color: {c["text_primary"]};
    font-family: {t["sans"]};
    font-size: 13px;
}}
QListWidget {{
    background-color: {c["bg_surface"]};
    border: none;
    outline: none;
    padding: {s["xs"]};
}}
QListWidget::item {{
    padding: {s["sm"]} {s["md"]};
    border-radius: {r["sm"]};
    margin-bottom: 2px;
    color: {c["text_secondary"]};
}}
QListWidget::item:selected {{
    background-color: {c["selection_bg"]};
    color: {c["accent"]};
    font-weight: 600;
}}
QListWidget::item:hover {{
    background-color: {c["bg_elevated"]};
    color: {c["text_primary"]};
}}
QTableWidget {{
    background-color: {c["bg_surface"]};
    border: 1px solid {c["border"]};
    gridline-color: {c["border_subtle"]};
    border-radius: {r["md"]};
    color: {c["text_primary"]};
}}
QTableWidget::item:selected {{
    background-color: {c["selection_bg"]};
    color: {c["text_primary"]};
}}
QHeaderView::section {{
    background-color: {c["bg_elevated"]};
    color: {c["text_secondary"]};
    padding: {s["sm"]};
    border: none;
    border-bottom: 1px solid {c["border"]};
    font-weight: 600;
}}
QLineEdit, QTextEdit {{
    background-color: {c["bg_elevated"]};
    border: 1px solid {c["border"]};
    color: {c["text_primary"]};
    border-radius: {r["sm"]};
    padding: {s["sm"]};
}}
QLineEdit:focus, QTextEdit:focus {{
    border: 1px solid {c["accent"]};
}}
QLineEdit:disabled, QTextEdit:disabled {{
    background-color: {c["bg_base"]};
    color: {c["text_secondary"]};
    border-color: {c["border_subtle"]};
}}
QComboBox {{
    background-color: {c["bg_elevated"]};
    border: 1px solid {c["border"]};
    color: {c["text_primary"]};
    border-radius: {r["sm"]};
    padding: {s["sm"]};
    min-height: 24px;
}}
QComboBox:hover {{
    border-color: {c["accent"]};
}}
QComboBox:focus {{
    border: 1px solid {c["accent"]};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 20px;
    border-left-width: 0px;
    border-top-right-radius: {r["sm"]};
    border-bottom-right-radius: {r["sm"]};
}}
QCheckBox {{
    color: {c["text_primary"]};
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {c["border"]};
    border-radius: {r["sm"]};
    background-color: {c["bg_elevated"]};
}}
QCheckBox::indicator:hover {{
    border-color: {c["accent"]};
}}
QCheckBox::indicator:checked {{
    background-color: {c["accent"]};
    border-color: {c["accent"]};
}}
QPushButton {{
    background-color: {c["bg_elevated"]};
    color: {c["text_primary"]};
    border: 1px solid {c["border"]};
    padding: {s["sm"]} {s["md"]};
    border-radius: {r["md"]};
    font-weight: 600;
    min-height: 28px;
}}
QPushButton:hover {{
    background-color: {c["bg_base"]};
    border-color: {c["accent"]};
}}
QPushButton:pressed {{
    background-color: {c["bg_surface"]};
    border-color: {c["accent_pressed"]};
}}
QPushButton:disabled {{
    background-color: {c["bg_base"]};
    color: {c["text_secondary"]};
    border-color: {c["border_subtle"]};
}}
QPushButton[primary="true"] {{
    background-color: {c["accent"]};
    color: #FFFFFF;
    border: 1px solid {c["accent"]};
}}
QPushButton[primary="true"]:hover {{
    background-color: {c["accent_hover"]};
}}
QPushButton[primary="true"]:pressed {{
    background-color: {c["accent_pressed"]};
}}
QLabel {{
    color: {c["text_secondary"]};
    background-color: transparent;
    padding: 2px;
    margin: 2px;
}}
QProgressBar {{
    border: 1px solid {c["border"]};
    border-radius: {r["sm"]};
    text-align: center;
    color: {c["text_primary"]};
    background-color: {c["bg_elevated"]};
    min-height: 20px;
    max-height: 24px;
    margin-top: 4px;
    margin-bottom: 4px;
}}
QProgressBar::chunk {{
    background-color: {c["accent"]};
    border-radius: {r["sm"]};
}}
QToolBar {{
    background-color: {c["bg_surface"]};
    border-bottom: 1px solid {c["border_subtle"]};
    spacing: {s["sm"]};
    padding: {s["xs"]};
}}
QStatusBar {{
    background-color: {c["bg_surface"]};
    color: {c["text_secondary"]};
    border-top: 1px solid {c["border_subtle"]};
    font-family: {t["mono"]};
    font-size: 11px;
}}
QScrollBar:vertical {{
    background: {c["bg_surface"]};
    width: 8px;
    margin: 0px;
}}
QScrollBar::handle:vertical {{
    background: {c["border"]};
    border-radius: 4px;
    min-height: 20px;
}}
QScrollBar:horizontal {{
    background: {c["bg_surface"]};
    height: 8px;
    margin: 0px;
}}
QScrollBar::handle:horizontal {{
    background: {c["border"]};
    border-radius: 4px;
    min-width: 20px;
}}
"""
