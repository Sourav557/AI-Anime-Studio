import json
import os

TOKENS = {
    "dark": {
        "background": "#0b0b10",
        "panel": "#12121a",
        "card": "#171722",
        "card_hover": "#1e1e2c",
        "border": "#262636",
        "text": "#f3f3f8",
        "muted": "#9a9ab0",
        "accent": "#7c5cff",
        "accent_2": "#22d3ee",
        "success": "#34d399",
        "warning": "#fbbf24",
        "danger": "#f87171",
        "glow": "rgba(124,92,255,0.22)"
    },
    "light": {
        "background": "#f4f4f9",
        "panel": "#ffffff",
        "card": "#ffffff",
        "card_hover": "#f0eefc",
        "border": "#e1e1ec",
        "text": "#14141f",
        "muted": "#5d5d73",
        "accent": "#7c5cff",
        "accent_2": "#0891b2",
        "success": "#047857",
        "warning": "#b45309",
        "danger": "#b91c1c",
        "glow": "rgba(124,92,255,0.14)"
    }
}

def get_stylesheet(theme_name="dark"):
    t = TOKENS.get(theme_name, TOKENS["dark"])
    return f"""
        QWidget {{
            background-color: {t['background']};
            color: {t['text']};
            font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            font-size: 13px;
        }}
        QPushButton#primaryBtn {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c5cff, stop:1 #5b8cff);
            border: none;
            border-radius: 12px;
            padding: 12px 24px;
            color: #ffffff;
            font-size: 14px;
            font-weight: 700;
        }}
        QPushButton#primaryBtn:hover {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8a6eff, stop:1 #6b9cff);
        }}
        QPushButton#secondaryBtn {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 12px;
            padding: 12px 20px;
            color: {t['text']};
            font-weight: 600;
        }}
        QPushButton#secondaryBtn:hover {{
            background-color: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QListWidget {{
            background-color: {t['panel']};
            border: 1px solid {t['border']};
            border-radius: 12px;
            padding: 6px;
        }}
        QListWidget::item {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 10px;
            margin: 4px 0px;
            padding: 12px;
            color: {t['text']};
        }}
        QListWidget::item:hover {{
            background-color: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QFrame#panelFrame {{
            background-color: {t['panel']};
            border-left: 1px solid {t['border']};
        }}
    """
