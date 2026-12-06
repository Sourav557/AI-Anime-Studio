"""Professional design tokens for Anime AI Studio UI.

These are the single source of truth for spacing, type, color and breakpoints.
Widgets must consume tokens instead of hard-coded pixel values.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    bg_app: str = "#0B0D12"
    bg_panel: str = "#12151C"
    bg_elevated: str = "#181C25"
    bg_input: str = "#0F1218"
    border: str = "#252B36"
    border_strong: str = "#343C4A"
    text: str = "#E8EAF0"
    text_secondary: str = "#A7AFBE"
    text_muted: str = "#7D8797"
    accent: str = "#7C5CFF"
    accent_hover: str = "#8F74FF"
    info: str = "#22D3EE"
    success: str = "#34D399"
    warning: str = "#FBBF24"
    danger: str = "#F87171"


@dataclass(frozen=True)
class Spacing:
    xxs: int = 4
    xs: int = 8
    sm: int = 12
    md: int = 16
    lg: int = 24
    xl: int = 32


@dataclass(frozen=True)
class TypeScale:
    display: int = 28
    title: int = 20
    section: int = 14
    body: int = 13
    label: int = 12
    caption: int = 11


@dataclass(frozen=True)
class Controls:
    compact: int = 28
    standard: int = 32
    primary: int = 36
    icon: int = 16
    toolbar_icon: int = 20
    radius_sm: int = 4
    radius_md: int = 6
    radius_lg: int = 8
    radius_dialog: int = 12


@dataclass(frozen=True)
class Breakpoints:
    wide: int = 1600
    desktop: int = 1366
    compact: int = 1280


PALETTE = Palette()
SPACING = Spacing()
TYPE = TypeScale()
CONTROLS = Controls()
BREAKPOINTS = Breakpoints()


def compact_mode(width: int) -> bool:
    return width < BREAKPOINTS.desktop


def very_compact(width: int) -> bool:
    return width < BREAKPOINTS.compact


def base_qss() -> str:
    p = PALETTE
    return f"""
    QWidget {{
        color: {p.text};
        font-family: "Segoe UI Variable", "Segoe UI", Inter, sans-serif;
        font-size: {TYPE.body}px;
    }}
    QMainWindow, QWidget#editorRoot {{
        background: {p.bg_app};
    }}
    QFrame#panel, QWidget#panel {{
        background: {p.bg_panel};
        border: 1px solid {p.border};
        border-radius: {CONTROLS.radius_lg}px;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        min-height: {CONTROLS.standard}px;
        padding: 0 {SPACING.xs}px;
        background: {p.bg_input};
        border: 1px solid {p.border};
        border-radius: {CONTROLS.radius_sm}px;
        color: {p.text};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 2px solid {p.accent};
    }}
    QPushButton {{
        min-height: {CONTROLS.standard}px;
        padding: 0 {SPACING.sm}px;
        background: {p.bg_elevated};
        border: 1px solid {p.border};
        border-radius: {CONTROLS.radius_sm}px;
        color: {p.text};
    }}
    QPushButton:hover {{
        background: {p.bg_panel};
        border-color: {p.border_strong};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background: {p.bg_panel};
    }}
    QPushButton:focus, QToolButton:focus {{
        border: 1px solid {p.accent};
        background: {p.bg_panel};
    }}
    QToolTip {{
        background: {p.bg_elevated};
        color: {p.text};
        border: 1px solid {p.border_strong};
    }}
    """
