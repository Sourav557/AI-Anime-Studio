"""Design token theme system for Anime AI Studio (Phase 1)."""

TOKENS = {
    "color": {
        "bg_base": "#121212",
        "bg_surface": "#1e1e1e",
        "bg_elevated": "#252526",
        "border": "#333333",
        "text_primary": "#ffffff",
        "text_secondary": "#cccccc",
        "accent": "#0e639c",
        "accent_hover": "#1177bb",
        "danger": "#d9534f",
        "success": "#5cb85c"
    },
    "spacing": {
        "xs": "4px",
        "sm": "8px",
        "md": "16px",
        "lg": "24px",
        "xl": "32px"
    },
    "radius": {
        "sm": "3px",
        "md": "4px",
        "lg": "6px"
    },
    "typography": {
        "family": "'Segoe UI', Arial, sans-serif",
        "size_sm": "12px",
        "size_md": "13px",
        "size_lg": "16px"
    }
}

def generate_stylesheet(theme: str = "dark") -> str:
    c = TOKENS["color"]
    s = TOKENS["spacing"]
    r = TOKENS["radius"]
    t = TOKENS["typography"]

    if theme == "light":
        c = {
            "bg_base": "#f5f5f5",
            "bg_surface": "#ffffff",
            "bg_elevated": "#e0e0e0",
            "border": "#cccccc",
            "text_primary": "#111111",
            "text_secondary": "#555555",
            "accent": "#007acc",
            "accent_hover": "#005999",
            "danger": "#d9534f",
            "success": "#5cb85c"
        }

    return f"""
QMainWindow {{
    background-color: {c["bg_base"]};
    color: {c["text_primary"]};
}}
QWidget {{
    background-color: {c["bg_surface"]};
    color: {c["text_primary"]};
    font-family: {t["family"]};
    font-size: {t["size_md"]};
}}
QListWidget, QTableWidget, QComboBox, QLineEdit, QTextEdit {{
    background-color: {c["bg_elevated"]};
    border: 1px solid {c["border"]};
    color: {c["text_primary"]};
    border-radius: {r["md"]};
    padding: {s["xs"]};
}}
QListWidget::item:selected, QTableWidget::item:selected {{
    background-color: {c["accent"]};
    color: {c["text_primary"]};
}}
QPushButton {{
    background-color: {c["accent"]};
    color: {c["text_primary"]};
    border: none;
    padding: {s["sm"]} {s["md"]};
    border-radius: {r["md"]};
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {c["accent_hover"]};
}}
QLabel {{
    color: {c["text_secondary"]};
    background-color: transparent;
}}
QProgressBar {{
    border: 1px solid {c["border"]};
    border-radius: {r["md"]};
    text-align: center;
    color: {c["text_primary"]};
    background-color: {c["bg_elevated"]};
}}
QProgressBar::chunk {{
    background-color: {c["accent"]};
    border-radius: {r["sm"]};
}}
QToolBar {{
    background-color: {c["bg_elevated"]};
    border-bottom: 1px solid {c["border"]};
    spacing: {s["sm"]};
    padding: {s["xs"]};
}}
QStatusBar {{
    background-color: {c["accent"]};
    color: {c["text_primary"]};
    font-weight: bold;
}}
"""
