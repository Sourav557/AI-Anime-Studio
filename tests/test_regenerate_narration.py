import shutil

from core.audio import regenerate
from core.project import Project, Segment


class FakeEngine:
    def __init__(self, source):
        self.source = source

    async def synthesize(self, text, mp3_path, voice=None, **kwargs):
        shutil.copy(self.source, mp3_path)


def test_regenerate_updates_segment_audio(tmp_path, monkeypatch):
    source = "samples/audio/segment_1.wav"
    project = Project(name="x", source_type="comic", source_files=[])
    project.segments = [Segment(id=1, narration="hello", voice_outdated=True)]
    monkeypatch.setattr(
        regenerate, "run_ffmpeg",
        lambda args: shutil.copy(source, args[-1]))
    results = regenerate.regenerate_narration(
        project, ["1"], str(tmp_path), engine=FakeEngine(source))
    assert "1" in results
    assert project.segments[0].audio.file.endswith("segment_1.wav")
    assert project.segments[0].voice_outdated is False
    assert project.segments[0].audio.duration > 0
    assert project.settings["generations"][0]["model_id"] == "edge-tts"

