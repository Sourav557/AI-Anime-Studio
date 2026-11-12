"""Tests for the multilingual voice catalog and Voice Studio."""
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from core.audio.voice_catalog import LANGUAGE_CHOICES, VOICE_CATALOG, voices_for
from core.project import Project
from ui.components.voice_studio import VoiceCard, VoiceStudioView


def test_catalog_is_multilingual_and_unique():
    ids = [voice["id"] for voice in VOICE_CATALOG]
    assert len(ids) == len(set(ids))
    assert len(VOICE_CATALOG) >= 40
    assert len(LANGUAGE_CHOICES) >= 12
    assert voices_for(language="Japanese")
    assert voices_for(gender="Female", query="Ava")


def test_voice_studio_filters_and_applies():
    app = QApplication.instance() or QApplication(sys.argv)
    project = Project(settings={"voice": "en-US-AvaNeural"})
    view = VoiceStudioView(project=project)
    assert view.selected_voice["id"] == "en-US-AvaNeural"
    view.language_filter.setCurrentText("Japanese")
    app.processEvents()
    assert view.voice_cards
    assert all(card.voice_data["language"] == "Japanese" for card in view.voice_cards)
    view.language_filter.setCurrentText("All languages")
    view.search_input.setText("Prabhat")
    app.processEvents()
    assert len(view.voice_cards) == 1
    view.on_voice_selected(view.voice_cards[0].voice_data)
    messages = []
    original = QMessageBox.information
    QMessageBox.information = lambda *args, **kwargs: messages.append(True)
    try:
        view._apply_selected_voice()
    finally:
        QMessageBox.information = original
    assert project.settings["voice"] == "en-IN-PrabhatNeural"
    assert project.settings["tts_provider"] == "edge"
    assert messages
    view.close()


def test_creation_tabs_open_without_key():
    app = QApplication.instance() or QApplication(sys.argv)
    view = VoiceStudioView(project=Project())
    assert view.tab_buttons[1].isEnabled()
    assert view.tab_buttons[2].isEnabled()
    assert not view.btn_gen_candidates.isEnabled()
    assert not view.btn_pick_clone.isEnabled()
    assert not view.btn_clone.isEnabled()
    assert "coming soon" in view.design_badge.text().lower()
    assert "coming soon" in view.clone_badge.text().lower()
    assert "Soon" in view.tab_buttons[1].text()
    assert "Soon" in view.tab_buttons[2].text()
    view.close()


def test_creation_calls_are_hard_gated(monkeypatch):
    app = QApplication.instance() or QApplication(sys.argv)
    project = Project(settings={"elevenlabs_key": "fake-key"})
    import ui.components.voice_studio as studio
    called = []
    monkeypatch.setattr(studio, "design_elevenlabs_voice",
                        lambda *a, **k: called.append("design"))
    monkeypatch.setattr(studio, "clone_elevenlabs_voice",
                        lambda *a, **k: called.append("clone"))
    monkeypatch.setattr(studio.QMessageBox, "information",
                        lambda *a, **k: None)
    view = studio.VoiceStudioView(project=project)
    view.design_voice()
    view.clone_files = ["fake.mp3"]
    view.consent_check.setChecked(True)
    view.clone_voice()
    assert called == []
    view.close()


def test_voice_preview_can_stop():
    app = QApplication.instance() or QApplication(sys.argv)
    view = VoiceStudioView(project=Project())
    view.provider_filter.setCurrentText("Edge")
    app.processEvents()
    assert view.voice_cards
    card = view.voice_cards[0]
    card.set_playing(True)
    assert card.btn_play.state() == "playing"
    view.stop_preview()
    assert not card.is_playing
    assert card.btn_play.state() == "idle"
    view.close()
