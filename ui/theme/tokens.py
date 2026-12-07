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
        "accent_text": "#b9a6ff",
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
        "accent_text": "#5b3fd1",
        "accent_2": "#0891b2",
        "success": "#047857",
        "warning": "#b45309",
        "danger": "#b91c1c",
        "glow": "rgba(124,92,255,0.14)"
    }
}

# Legacy views (asset board, timeline, voice studio) still read the old nested
# palette shape. Build an alias table from the flat tokens so both shapes work
# while those views are migrated.
TOKENS["color"] = {}
for _name in ("dark", "light"):
    _t = TOKENS[_name]
    TOKENS["color"][_name] = {
        "bg_base": _t["background"],
        "bg_surface": _t["panel"],
        "bg_elevated": _t["card"],
        "border": _t["border"],
        "accent": _t["accent"],
        "accent_hover": "#6a4df0",
        "selection_bg": "#2e7c5cff" if _name == "dark" else "#1a7c5cff",
        "text_primary": _t["text"],
        "text_secondary": _t["muted"],
        "success": _t["success"],
        "info": _t["accent_2"],
    }

def get_stylesheet(theme_name="dark"):
    return build_qss(theme_name)

def build_qss(theme_name="dark"):
    t = TOKENS.get(theme_name, TOKENS["dark"])
    return f"""
        QWidget {{
            background-color: transparent;
            color: {t['text']};
            font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            font-size: 13px;
        }}
        QFrame#statBarFrame {{
            background-color: {t['background']};
            border-top: 1px solid {t['border']};
        }}
        QPushButton#themeToggleBtn {{
            border: 1px solid {t['border']};
            border-radius: 8px;
            padding: 6px 12px;
            font-size: 12px;
            font-weight: 600;
            color: {t['text']};
            background: {t['card']};
        }}
        QPushButton#themeToggleBtn:hover {{
            background: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QPushButton#typeCard {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 14px;
            text-align: left;
            padding: 0px;
        }}
        QPushButton#typeCard:hover {{
            background-color: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QPushButton#typeCard:checked {{
            border-color: {t['accent']};
            border-width: 1.5px;
            background-color: {t['card_hover']};
        }}
        QPushButton#primaryBtn {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 #5b8cff);
            border: none;
            border-radius: 12px;
            padding: 12px 18px;
            color: #ffffff;
            font-size: 14px;
            font-weight: 600;
        }}
        QPushButton#primaryBtn:hover {{
            filter: brightness(1.1);
        }}
        QPushButton#secondaryBtn {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 12px;
            padding: 12px 18px;
            color: {t['text']};
            font-weight: 600;
        }}
        QPushButton#secondaryBtn:hover {{
            background-color: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QPushButton#linkBtn {{
            background: transparent;
            border: none;
            color: {t['muted']};
            font-size: 13px;
            text-align: left;
            padding: 0px;
        }}
        QPushButton#linkBtn:hover {{
            color: {t['text']};
        }}
        QFrame#dropZone {{
            background-color: transparent;
            border: 1.5px dashed {t['border']};
            border-radius: 14px;
        }}
        QFrame#dropZone:hover {{
            border-color: {t['accent']};
            background-color: {t['glow']};
        }}
        QFrame#readyBox {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 12px;
        }}
        QListWidget#recentList {{
            background-color: transparent;
            border: none;
            outline: none;
        }}
        QListWidget#recentList::item {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 14px;
            margin-bottom: 10px;
            padding: 4px;
        }}
        QListWidget#recentList::item:hover {{
            background-color: {t['card_hover']};
            border-color: {t['accent']};
        }}
        QLineEdit#searchBox {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 10px;
            padding: 6px 12px;
            color: {t['text']};
            font-size: 13px;
            width: 150px;
        }}
        QLineEdit#searchBox:focus {{
            border-color: {t['accent']};
        }}
        QLabel#chip {{
            font-size: 11px;
            padding: 2px 8px;
            border-radius: 99px;
            border: 1px solid {t['border']};
            color: {t['muted']};
            background: transparent;
        }}
        QLabel#chipWarning {{
            font-size: 11px;
            padding: 2px 8px;
            border-radius: 99px;
            border: 1px solid rgba(251,191,36,0.4);
            color: {t['warning']};
            background: transparent;
        }}
        QLabel#openLink {{
            color: {t['muted']};
            font-size: 12px;
            background: transparent;
        }}
        QFrame#panelFrame {{
            background-color: {t['panel']};
            border-left: 1px solid {t['border']};
        }}
    """
