"""Sidechain music ducking graph."""
from core.editor.render import _duck_audio_buses


def test_music_is_ducked_under_dialogue():
    labels, filters = _duck_audio_buses(
        {"dialogue": ["a1"], "music": ["a2"], "effects": []},
        {"auto_duck": True})
    assert labels == ["a_main_out", "a_music_duck"]
    assert any("sidechaincompress" in item for item in filters)
    assert any("asplit=2" in item for item in filters)


def test_ducking_can_be_disabled():
    labels, filters = _duck_audio_buses(
        {"dialogue": ["a1"], "music": ["a2"]}, {"auto_duck": False})
    assert labels is None
    assert filters == []
