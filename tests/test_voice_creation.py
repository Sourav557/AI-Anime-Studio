"""Tests for ElevenLabs design/clone requests."""
from types import SimpleNamespace

from core.audio.voice_creation import clone_elevenlabs_voice, design_elevenlabs_voice


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = "error"

    def json(self):
        return self._payload


def test_design_voice_creates_from_preview(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/design"):
            return _Response({"previews": [{"generated_voice_id": "preview-1"}]})
        return _Response({"voice_id": "voice-1"})

    monkeypatch.setattr("core.audio.voice_creation.requests.post", fake_post)
    assert design_elevenlabs_voice("key", "warm narrator", "Narrator") == "voice-1"
    assert len(calls) == 2
    assert calls[0][0].endswith("/text-to-voice/design")


def test_clone_voice_uploads_files(tmp_path, monkeypatch):
    sample = tmp_path / "sample.mp3"
    sample.write_bytes(b"fake audio")
    calls = []

    def fake_post(url, **kwargs):
        calls.append(kwargs)
        return _Response({"voice_id": "clone-1"})

    monkeypatch.setattr("core.audio.voice_creation.requests.post", fake_post)
    assert clone_elevenlabs_voice("key", "Clone", [str(sample)]) == "clone-1"
    assert calls[0]["data"]["name"] == "Clone"
    assert calls[0]["files"]
