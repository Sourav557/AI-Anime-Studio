import pytest

from core.dubbing import create_dub_sync, dub_summary
from core.project import Project, Segment, Visual


def make_project():
    project = Project(name="ep")
    project.settings["voice"] = "en-US-AvaMultilingualNeural"
    project.segments = [
        Segment(id=1, narration="Hello", visual=Visual(
            type="image", file="a.jpg", start=0, end=2)),
        Segment(id=2, narration="Goodbye", visual=Visual(
            type="image", file="b.jpg", start=2, end=3)),
        Segment(id=3, narration="", visual=Visual(
            type="image", file="c.jpg", start=3, end=5)),
    ]
    return project


def test_dub_preserves_original_and_flags_overflow(tmp_path):
    project = make_project()
    async def translate(text, language):
        return f"{text} [{language}]"

    async def synthesize(text, path, voice):
        with open(path, "wb") as handle:
            handle.write(b"audio")
        return 2.5 if text.startswith("Hello") else 0.5

    track = create_dub_sync(
        project, "es", translate, synthesize, str(tmp_path), "es-voice")
    assert project.segments[0].narration == "Hello"
    assert track["segments"][0]["text"] == "Hello [es]"
    assert track["overflow_segments"] == [1]
    assert len(track["segments"]) == 2
    assert dub_summary(project)[0]["language"] == "es"


def test_empty_translation_raises(tmp_path):
    async def translate(text, language):
        return ""

    async def synthesize(text, path, voice):
        return 1.0

    with pytest.raises(ValueError):
        create_dub_sync(
            make_project(), "fr", translate, synthesize, str(tmp_path))


