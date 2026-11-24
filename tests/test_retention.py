"""Tests for first-30-second retention audit."""
from core.editor.model import Timeline, TimelineClip
from core.project import Project, Segment, Visual
from core.quality.retention import audit_retention


def test_retention_flags_dead_air_and_slow_hook():
    project = Project(name="r", source_type="comic", source_files=[])
    project.segments = [
        Segment(id=1, visual=Visual(type="image", file="a.jpg", start=4.5, end=10),
                narration="one two three"),
        Segment(id=2, visual=Visual(type="image", file="b.jpg", start=10, end=20),
                narration="more words here for pace " * 20),
    ]
    timeline = Timeline()
    timeline.add(TimelineClip(source_path="a.jpg", start=4.5, duration=5,
                              track=0, role="video", media_type="image"))
    timeline.add(TimelineClip(source_path="b.jpg", start=10, duration=10,
                              track=0, role="video", media_type="image"))
    report = audit_retention(project, timeline)
    assert report.score < 10
    assert any("dead air" in issue.lower() for issue in report.issues)
    assert any("3 seconds" in issue for issue in report.issues)
