"""Shared visual tokens for the Assemble editor."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EditorTokens:
    background: str = "#08080d"
    panel: str = "#0d0d14"
    panel_raised: str = "#151520"
    panel_hover: str = "#1e1e2c"
    border: str = "#262636"
    border_strong: str = "#303044"
    text: str = "#ececf5"
    text_muted: str = "#8d8da6"
    accent: str = "#7c5cff"
    accent_soft: str = "#a78bfa"
    teal: str = "#22d3ee"
    success: str = "#34d399"
    warning: str = "#fbbf24"

    space_1: int = 4
    space_2: int = 8
    space_3: int = 12
    space_4: int = 16
    space_5: int = 24

    radius_sm: int = 6
    radius_md: int = 9
    radius_lg: int = 12

    control_h: int = 32
    timeline_track_h: int = 44
    media_card_w: int = 156
    media_card_h: int = 116


EDITOR = EditorTokens()
