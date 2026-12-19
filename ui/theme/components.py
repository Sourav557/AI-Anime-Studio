"""Application QSS entry point (delegates to ui.theme.qss).

Kept as the stable import for main.py; the stylesheet itself is generated
from design tokens in ui.theme.qss so there is exactly one theme.
"""
from __future__ import annotations

from ui.theme.qss import build_app_qss


def build_component_qss(theme_name: str = "dark") -> str:
    return build_app_qss(theme_name)
