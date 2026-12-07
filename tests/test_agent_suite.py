from core.agent.suite import CreativeAgentSuite
from core.editor.model import Timeline, TimelineClip
from core.project import Project, Segment, Visual


def project():
    p = Project(name="Suite", source_type="comic", source_files=[])
    p.segments = [Segment(
        id=1, visual=Visual(type="image", file="a.jpg", start=0, end=2),
        narration="line")]
    return p


def timeline():
    t = Timeline(name="cut")
    t.add(TimelineClip(source_path="a.jpg", start=0, duration=2,
                       media_type="image", role="video"))
    return t


def test_editor_and_audio_stages_run_without_provider():
    suite = CreativeAgentSuite(project(), timeline())
    report = suite.run(("editor", "audio"))
    assert report.stages[0].ok
    assert report.stages[1].ok
    assert "editor=ok" in report.summary()


def test_script_stage_requires_provider():
    suite = CreativeAgentSuite(project(), timeline())
    try:
        suite.run(("script",))
        assert False
    except ValueError as exc:
        assert "provider" in str(exc)
