"""Token definitions and stylesheet generator for the design system (Phase 1)."""

TOKENS = {
    "color": {
        "dark": {
            "bg_base": "#0B0C0E",
            "bg_surface": "#121418",
            "bg_elevated": "#1A1D24",
            "border": "rgba(255, 255, 255, 0.10)",
            "border_subtle": "rgba(255, 255, 255, 0.06)",
            "text_primary": "#F2F3F5",
            "text_secondary": "#A8ADB8",
            "accent": "#6E56F8",
            "accent_hover": "#7C65F9",
            "accent_pressed": "#5B42D9",
            "selection_bg": "rgba(110, 86, 248, 0.14)",
            "danger": "#F87171",
            "success": "#4ADE80",
            "thumb_bg": "#121418"
        },
        "light": {
            "bg_base": "#F8F9FA",
            "bg_surface": "#FFFFFF",
            "bg_elevated": "#F3F4F6",
            "border": "rgba(0, 0, 0, 0.10)",
            "border_subtle": "rgba(0, 0, 0, 0.06)",
            "text_primary": "#111827",
            "text_secondary": "#4B5563",
            "accent": "#6E56F8",
            "accent_hover": "#5B42D9",
            "accent_pressed": "#4C32C4",
            "selection_bg": "rgba(110, 86, 248, 0.10)",
            "danger": "#DC2626",
            "success": "#16A34A",
            "thumb_bg": "#F3F4F6"
        }
    },
    "spacing": {
        "xs": "4px",
        "sm": "8px",
        "md": "16px",
        "lg": "24px",
        "xl": "32px"
    },
    "radius": {
        "sm": "4px",
        "md": "8px",
        "lg": "12px"
    },
    "typography": {
        "sans": "Inter, 'Segoe UI', Arial, sans-serif",
        "mono": "JetBrains Mono, Consolas, monospace"
    }
}

def build_qss(theme: str = "dark") -> str:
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
QHeaderView::section {{
    background-color: {c["bg_elevated"]};
    color: {c["text_secondary"]};
    padding: {s["sm"]};
    border: none;
    border-bottom: 1px solid {c["border"]};
    font-weight: 600;
}}
QComboBox, QLineEdit, QTextEdit {{
    background-color: {c["bg_elevated"]};
    border: 1px solid {c["border"]};
    color: {c["text_primary"]};
    border-radius: {r["sm"]};
    padding: {s["sm"]};
}}
QPushButton {{
    background-color: {c["bg_elevated"]};
    color: {c["text_primary"]};
    border: 1px solid {c["border"]};
    padding: {s["sm"]} {s["md"]};
    border-radius: {r["md"]};
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {c["bg_base"]};
    border-color: {c["accent"]};
}}
QPushButton:pressed {{
    background-color: {c["bg_surface"]};
}}
/* Primary action button style */
QPushButton[primary="true"] {{
    background-color: {c["accent"]};
    color: #FFFFFF;
    border: 1px solid {c["accent"]};
}}
QPushButton[primary="true"]:hover {{
    background-color: {c["accent_hover"]};
}}
QLabel {{
    color: {c["text_secondary"]};
    background-color: transparent;
}}
QProgressBar {{
    border: 1px solid {c["border"]};
    border-radius: {r["sm"]};
    text-align: center;
    color: {c["text_primary"]};
    background-color: {c["bg_elevated"]};
    max-height: 16px;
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
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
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
