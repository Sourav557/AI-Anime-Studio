"""Enhanced QSS stylesheet generator with flat tokens."""

from ui.theme.tokens import TOKENS

def build_component_qss(theme_name: str = "dark") -> str:
    t = TOKENS.get(theme_name, TOKENS["dark"])

    return f"""
QMainWindow {{
    background-color: {t["background"]};
    color: {t["text"]};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
}}
QWidget {{
    background-color: {t["panel"]};
    color: {t["text"]};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
}}
QListWidget {{
    background-color: {t["panel"]};
    border: none;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    padding: 8px 12px;
    border-radius: 6px;
    margin-bottom: 2px;
    color: {t["muted"]};
}}
QListWidget::item:selected {{
    background-color: {t["card_hover"]};
    color: {t["accent"]};
    font-weight: 600;
}}
QListWidget::item:hover {{
    background-color: {t["card_hover"]};
    color: {t["text"]};
}}
QLineEdit, QTextEdit {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    color: {t["text"]};
    border-radius: 6px;
    padding: 8px;
}}
QLineEdit:focus, QTextEdit:focus {{
    border: 1px solid {t["accent"]};
}}
QPushButton {{
    background-color: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    padding: 8px 16px;
    border-radius: 8px;
    font-weight: 600;
    min-height: 28px;
}}
QPushButton:hover {{
    background-color: {t["card_hover"]};
    border-color: {t["accent"]};
}}
QPushButton#primaryBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c5cff, stop:1 #5b8cff);
    color: #FFFFFF;
    border: none;
}}
QLabel {{
    color: {t["muted"]};
    background-color: transparent;
    padding: 2px;
    margin: 2px;
}}
QStatusBar {{
    background-color: {t["panel"]};
    color: {t["muted"]};
    border-top: 1px solid {t["border"]};
    font-size: 11px;
}}
"""
