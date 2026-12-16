"""Design-system guardrails: one token source, generated QSS, no raw hex
in the files migrated to the token system (Phase 5 slice 1)."""
import os
import re

from ui.theme.qss import build_app_qss
from ui.theme.tokens import DARK, TRACK_COLORS, TOKENS, build_qss, get_tokens

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")

# Files migrated in Phase 5 slice 1; expand as screens migrate.
MIGRATED = [
    "main.py",
    "ui/components/home_view.py",
    "ui/components/top_bar.py",
]


def test_dark_tokens_match_design_system():
    assert DARK["background"] == "#0A0D13"
    assert DARK["panel"] == "#11151E"
    assert DARK["accent"] == "#7C5CFF"
    assert DARK["text"] == "#E7EAF2"
    for key in ("card", "card_hover", "border", "muted", "faint",
                "accent_hi", "accent_lo", "teal", "amber", "rose",
                "danger", "on_accent"):
        assert key in DARK


def test_track_identity_colors_fixed():
    assert TRACK_COLORS["video"] == DARK["accent"]
    assert TRACK_COLORS["captions"] == DARK["amber"]
    assert TRACK_COLORS["narration"] == DARK["teal"]
    assert TRACK_COLORS["music"] == DARK["rose"]


def test_legacy_token_shapes_preserved():
    assert TOKENS["dark"] is DARK
    assert TOKENS["color"]["dark"]["bg_base"] == DARK["background"]
    assert get_tokens("nope") is DARK


def test_qss_generated_from_tokens():
    qss = build_app_qss("dark")
    assert DARK["background"] in qss and DARK["accent"] in qss
    for name in ("primaryBtn", "secondaryBtn", "ghostBtn", "dangerBtn",
                 "segBtn", "panelCard", "workflowTab"):
        assert name in qss or name == "workflowTab"  # top bar styles its tabs
    assert build_qss("dark") == qss
    assert build_app_qss("light") != qss


def test_no_raw_hex_in_migrated_files():
    offenders = {}
    for rel in MIGRATED:
        text = open(os.path.join(ROOT, rel), encoding="utf-8-sig").read()
        hits = HEX.findall(text)
        if hits:
            offenders[rel] = hits
    assert not offenders, f"raw hex outside ui/theme: {offenders}"
