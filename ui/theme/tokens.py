"""Design tokens: single source of truth for AI Anime Studio UI.

Palette/type/spacing from ai-anime-studio-design-system.md (2026-12-16),
derived via UI UX Pro Max + the approved redesign prototype. Widgets must
consume these tokens (directly or via ui.theme.qss); no hard-coded hex,
font sizes, or radii outside ui/theme/.
"""
from __future__ import annotations

DARK = {
    "background": "#0A0D13",   # bg: app background, monitor surround
    "panel": "#11151E",        # side panels, timeline background
    "card": "#151A26",         # panel2: cards, inputs, tab bodies
    "card_hover": "#1A2030",   # panel3: hover, buttons, selected rows
    "border": "#232B3D",
    "text": "#E7EAF2",
    "muted": "#98A1B5",
    "faint": "#626C82",
    "accent": "#7C5CFF",
    "accent_hi": "#8A68FF",
    "accent_lo": "#7148F5",
    "accent_text": "#9A7BFF",
    "accent_2": "#2DD4BF",     # teal
    "teal": "#2DD4BF",
    "amber": "#E8B34B",
    "caption_hi": "#FFD166",
    "rose": "#E06C8A",
    "success": "#2DD4BF",
    "warning": "#E8B34B",
    "danger": "#FF4757",
    "on_accent": "#FFFFFF",
    "glow": "rgba(124,92,255,0.22)",
}

LIGHT = {
    "background": "#F4F5F9", "panel": "#FFFFFF", "card": "#FFFFFF",
    "card_hover": "#EFEDFC", "border": "#DFE2EC", "text": "#141824",
    "muted": "#5A6378", "faint": "#8A93A8", "accent": "#6D4DF0",
    "accent_hi": "#7C5CFF", "accent_lo": "#5B3FD1",
    "accent_text": "#5B3FD1", "accent_2": "#0E9488", "teal": "#0E9488",
    "amber": "#B45309", "caption_hi": "#D97706", "rose": "#C2456B",
    "success": "#0E9488", "warning": "#B45309", "danger": "#D92D3E",
    "on_accent": "#FFFFFF", "glow": "rgba(109,77,240,0.14)",
}

TOKENS = {"dark": DARK, "light": LIGHT}

# Fixed semantic track identity colors (never recolored per theme).
TRACK_COLORS = {
    "video": DARK["accent"],      # violet
    "captions": DARK["amber"],    # amber
    "narration": DARK["teal"],    # teal
    "music": DARK["rose"],        # rose
    "audio": DARK["teal"],
    "text": DARK["amber"],
    "overlay": DARK["accent_text"],
}

# Typography (px), spacing (4px grid), radius, layout.
FONT_FAMILY = '"Inter", "Segoe UI", Roboto, sans-serif'
MONO_FAMILY = '"Consolas", "Roboto Mono", monospace'
TYPE = {"label": 10, "badge": 11, "secondary": 12, "body": 13,
        "panel_title": 14, "dialog_title": 16, "home_title": 22}
SPACING = {"xxs": 4, "xs": 8, "sm": 12, "md": 16, "lg": 24, "xl": 32}
RADIUS = {"clip": 6, "control": 7, "card": 10, "dialog": 10, "pill": 999}
LAYOUT = {"top_bar": 48, "status_bar": 24, "left_rail": 260,
          "right_panel": 324, "timeline": 304, "track_header": 132}

# Legacy nested palette shape still read by older views; alias from tokens.
TOKENS["color"] = {}
for _name in ("dark", "light"):
    _t = TOKENS[_name]
    TOKENS["color"][_name] = {
        "bg_base": _t["background"], "bg_surface": _t["panel"],
        "bg_elevated": _t["card"], "border": _t["border"],
        "accent": _t["accent"], "accent_hover": _t["accent_hi"],
        "selection_bg": "#2e7c5cff" if _name == "dark" else "#1a7c5cff",
        "text_primary": _t["text"], "text_secondary": _t["muted"],
        "success": _t["success"], "info": _t["accent_2"],
    }


def get_tokens(theme_name: str = "dark") -> dict:
    return TOKENS.get(theme_name, DARK)


def build_qss(theme_name: str = "dark") -> str:
    """Full application stylesheet (delegates to ui.theme.qss)."""
    from ui.theme.qss import build_app_qss
    return build_app_qss(theme_name)


def get_stylesheet(theme_name: str = "dark") -> str:
    return build_qss(theme_name)
