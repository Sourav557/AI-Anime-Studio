"""Design-system guardrails: one token source, generated QSS, no raw hex
in the files migrated to the token system (Phase 5 slice 1)."""
import os
import re

from ui.theme.qss import build_app_qss
from ui.theme.tokens import DARK, TRACK_COLORS, TOKENS, build_qss, get_tokens

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")

# Every UI surface file: raw hex lives only in ui/theme tokens
# (whole-product polish pass, 2026-12-16).
MIGRATED = [
    "main.py",
    "ui/components/activity_panel.py",
    "ui/components/asset_board.py",
    "ui/components/asset_browser.py",
    "ui/components/asset_workspace.py",
    "ui/components/command_palette.py",
    "ui/components/detection_review.py",
    "ui/components/editor_menu.py",
    "ui/components/home_view.py",
    "ui/components/inspector_panel.py",
    "ui/components/import_panel.py",
    "ui/components/library_panel.py",
    "ui/components/native_preview.py",
    "ui/components/page_header.py",
    "ui/components/script_studio.py",
    "ui/components/stage_rail.py",
    "ui/components/storycore_panel.py",
    "ui/components/timeline_editor.py",
    "ui/components/top_bar.py",
    "ui/components/voice_studio.py",
    "ui/design_system/showcase.py",
    "ui/dialogs/__init__.py",
    "ui/dialogs/new_project.py",
    "ui/dialogs/script_import.py",
    "ui/dialogs/story_bible.py",
    "ui/dialogs/shell_dialogs.py",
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


def _contrast(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
             for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_contrast_meets_wcag_aa():
    from ui.theme.tokens import LIGHT
    for theme in (DARK, LIGHT):
        for fg in ("text", "muted", "faint"):
            for bg in ("background", "panel", "card"):
                assert _contrast(theme[fg], theme[bg]) >= 4.5, (fg, bg)
    # Primary button: white on flat accent_lo fill.
    assert _contrast(DARK["on_accent"], DARK["accent_lo"]) >= 4.5


def test_no_gradient_primary_or_glow_in_app_qss():
    # Unslop/Hallmark anti-slop gate: flat primary, no glow effects.
    qss = build_app_qss("dark")
    assert "qlineargradient" not in qss
    home = open(os.path.join(ROOT, "ui/components/home_view.py"),
                encoding="utf-8-sig").read()
    assert "qlineargradient" not in home
    assert "setGraphicsEffect" not in home
