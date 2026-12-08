"""Tests for the local professional asset pack."""
from core.agent.asset_library import (
    choose_broll, choose_music, choose_sfx, scan_broll, scan_music,
    scan_sfx,
)


def test_asset_packs_exist():
    assert len(scan_broll()) >= 3
    assert len(scan_music()) >= 1
    assert len(scan_sfx()) >= 1


def test_asset_selection_prefers_orientation_and_mood():
    vertical = choose_broll("vertical", "dark")
    assert vertical is not None
    assert vertical.orientation in ("vertical", "any")
    assert choose_music("calm") is not None
    assert choose_sfx("impact") is not None
