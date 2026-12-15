"""Tests for SRT export."""
from core.project import Project, Segment, Visual
from core.subtitles import format_timestamp, project_to_srt, write_srt


def _project():
    return Project(name="srt", segments=[
        Segment(id=1, visual=Visual(type="clip", file="x.mp4", start=1.25, end=4.5),
                narration="First line."),
        Segment(id=2, visual=Visual(type="clip", file="x.mp4", start=5.0, end=7.0),
                narration=""),
        Segment(id=3, visual=Visual(type="clip", file="x.mp4", start=8.0, end=9.2),
                narration="Second line."),
    ])


def test_format_timestamp():
    assert format_timestamp(0) == "00:00:00,000"
    assert format_timestamp(3661.5) == "01:01:01,500"


def test_project_to_srt_skips_empty():
    text = project_to_srt(_project())
    assert "First line." in text
    assert "Second line." in text
    assert "00:00:00,000 --> 00:00:03,250" in text
    assert "00:00:05,250 --> 00:00:06,450" in text
    assert text.count("-->") == 2


def test_write_srt(tmp_path):
    target = tmp_path / "script.srt"
    assert write_srt(_project(), str(target)) == 2
    assert target.read_text(encoding="utf-8").count("-->") == 2
