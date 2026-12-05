from ui.theme.design_system import (
    BREAKPOINTS, CONTROLS, PALETTE, SPACING, TYPE, base_qss, compact_mode,
    very_compact,
)


def test_spacing_is_eight_grid():
    assert SPACING.xxs == 4
    assert SPACING.xs == 8
    assert SPACING.md == 16
    assert SPACING.lg == 24


def test_control_heights_ordered():
    assert CONTROLS.compact < CONTROLS.standard < CONTROLS.primary


def test_breakpoints():
    assert compact_mode(1280)
    assert compact_mode(1365)
    assert not compact_mode(1440)
    assert very_compact(1279)


def test_palette_contains_required_roles():
    for value in (PALETTE.bg_app, PALETTE.text, PALETTE.accent,
                  PALETTE.success, PALETTE.warning, PALETTE.danger):
        assert value.startswith("#") and len(value) == 7


def test_qss_uses_tokens():
    qss = base_qss()
    assert PALETTE.accent in qss
    assert f"{TYPE.body}px" in qss
    assert f"{CONTROLS.standard}px" in qss
