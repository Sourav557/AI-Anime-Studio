"""Shared visual tokens for the Assemble editor."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EditorTokens:
    background: str = "#0A0D13"
    panel: str = "#11151E"
    panel_raised: str = "#151A26"
    panel_hover: str = "#1A2030"
    border: str = "#232B3D"
    border_strong: str = "#2E3850"
    text: str = "#E7EAF2"
    text_muted: str = "#98A1B5"
    accent: str = "#7c5cff"
    accent_soft: str = "#9A7BFF"
    teal: str = "#2DD4BF"
    success: str = "#2DD4BF"
    warning: str = "#E8B34B"
    rose: str = "#E06C8A"
    caption_hi: str = "#FFD166"
    faint: str = "#626C82"

    space_1: int = 4
    space_2: int = 8
    space_3: int = 12
    space_4: int = 16
    space_5: int = 24

    radius_sm: int = 6
    radius_md: int = 9
    radius_lg: int = 12

    control_h: int = 32
    timeline_track_h: int = 56
    media_card_w: int = 156
    media_card_h: int = 116


EDITOR = EditorTokens()
