"""Tests for importing commercial provider voice catalogs."""
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from core.audio.provider_voices import (
    fetch_azure_voices, fetch_elevenlabs_voices, fetch_openai_voices,
)
from core.project import Project


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = "error"

    def json(self):
        return self._payload


def test_azure_voice_parse(monkeypatch):
    monkeypatch.setattr(
        "core.audio.provider_voices.requests.get",
        lambda *args, **kwargs: _Response([
            {"ShortName": "en-US-TestNeural", "DisplayName": "Test",
             "Locale": "en-US", "Gender": "Female"},
        ]))
    voices = fetch_azure_voices("key", "eastus")
    assert voices[0]["provider"] == "Azure"
    assert voices[0]["language"] == "English (US)"


def test_openai_fixed_voices():
    voices = fetch_openai_voices("key")
    assert len(voices) >= 6
    assert voices[0]["provider"] == "OpenAI"


def test_elevenlabs_voice_parse(monkeypatch):
    monkeypatch.setattr(
        "core.audio.provider_voices.requests.get",
        lambda *args, **kwargs: _Response({"voices": [{
            "voice_id": "abc", "name": "Narrator",
            "labels": {"language": "en-US", "gender": "male", "use_case": "narration"},
        }]}))
    voices = fetch_elevenlabs_voices("key")
    assert voices[0]["id"] == "abc"
    assert voices[0]["provider"] == "ElevenLabs"


def test_voice_studio_imports_provider_voices(monkeypatch):
    app = QApplication.instance() or QApplication([])
    project = Project(settings={
        "azure_speech_key": "key", "azure_speech_region": "eastus",
        "elevenlabs_key": "key",
    })
    import ui.components.voice_studio as studio
    monkeypatch.setattr(studio, "fetch_azure_voices", lambda *args: [
        {"id": "az", "name": "Azure Test", "locale": "en-US",
         "language": "English (US)", "gender": "Female",
         "style": "Neural", "provider": "Azure"}])
    monkeypatch.setattr(studio, "fetch_elevenlabs_voices", lambda *args: [
        {"id": "11", "name": "Eleven Test", "locale": "en-US",
         "language": "English (US)", "gender": "Male",
         "style": "Narrative", "provider": "ElevenLabs"}])
    monkeypatch.setattr(studio.QMessageBox, "information", lambda *args, **kwargs: None)
    view = studio.VoiceStudioView(project=project)
    view.import_provider_voices()
    assert len(view.provider_voices) == 2
    view.provider_filter.setCurrentText("ElevenLabs")
    app.processEvents()
    assert view.voice_cards[0].voice_data["provider"] == "ElevenLabs"
    view.close()
