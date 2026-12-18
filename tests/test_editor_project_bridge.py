"""Project and editor timeline must round-trip as one document."""
from core.editor.model import Timeline, TimelineClip
from core.project import Project, load_project, save_project


def test_project_persists_canonical_editor_sequences(tmp_path):
    project = Project(name="Bridge")
    project.segments = []
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 3, name="shot"))
    timeline.add(TimelineClip(
        "", 0, 2, track=3, role="caption", media_type="caption",
        text="Hook"))
    project.settings["sequences"] = {
        "seq1": {"name": "Sequence 01", "timeline": timeline.to_dict(),
                 "settings": {"width": 1080, "height": 1920, "fps": 30}},
    }
    project.settings["active_sequence"] = "seq1"
    path = tmp_path / "project.json"
    save_project(project, str(path))
    loaded = load_project(str(path))
    data = loaded.settings["sequences"]["seq1"]["timeline"]
    assert len(data["clips"]) == 2
    assert data["clips"][1]["role"] == "caption"
    assert data["clips"][1]["text"] == "Hook"


def test_editor_timeline_reads_project_sequences():
    from main import _editor_timeline
    project = Project(name="Bridge")
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 3))
    project.settings["sequences"] = {
        "seq1": {"name": "Sequence 01", "timeline": timeline.to_dict()}}
    project.settings["active_sequence"] = "seq1"
    loaded, sequence_map = _editor_timeline(project)
    assert loaded is not None
    assert len(loaded.clips) == 1
    assert "seq1" in sequence_map


def test_outdated_timeline_is_not_rendered():
    from main import _editor_timeline
    project = Project(name="Outdated")
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 3))
    project.settings["sequences"] = {
        "seq1": {"name": "Sequence 01", "timeline": timeline.to_dict()}}
    project.settings["active_sequence"] = "seq1"
    project.settings["timeline_outdated"] = True
    loaded, sequence_map = _editor_timeline(project)
    assert loaded is None
    assert sequence_map == {}


def test_edit_session_syncs_sequence_and_segments():
    from core.editor.session import EditSession
    project = Project(name="Session")
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 3))
    session = EditSession(project, timeline, active_sequence="seq1")
    session.sync_to_project()
    assert project.settings["active_sequence"] == "seq1"
    assert project.settings["timeline_outdated"] is False
    assert len(project.settings["sequences"]["seq1"]["timeline"]["clips"]) == 1
    assert len(project.segments) == 1


def test_pipeline_sync_writes_canonical_timeline():
    from core.editor.project_sync import ensure_timeline
    from core.project import Segment, Visual
    project = Project(name="Pipeline")
    project.segments = [Segment(
        id=1, visual=Visual(type="clip", file="samples/test.mp4",
                            start=0.0, end=3.0))]
    project.settings["timeline_outdated"] = True
    timeline = ensure_timeline(project)
    assert timeline is not None
    assert len(timeline.clips) == 1
    assert project.settings["timeline_outdated"] is False
    assert "seq1" in project.settings["sequences"]


def test_project_render_uses_editor_timeline(monkeypatch):
    import core.editor.render as editor_render
    import main
    calls = {}

    def fake_render(timeline, output_path, settings, sequence_map=None, **_kw):
        calls["clips"] = len(timeline.clips)
        calls["output"] = output_path
        with open(output_path, "wb") as handle:
            handle.write(b"fake-mp4")

    monkeypatch.setattr(editor_render, "render_timeline", fake_render)
    project = Project(name="Render")
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 3))
    project.settings["sequences"] = {
        "seq1": {"name": "Sequence 01", "timeline": timeline.to_dict()}}
    project.settings["active_sequence"] = "seq1"
    main._render_project_video(project, "out.mp4")
    assert calls["clips"] == 1
    assert calls["output"].endswith("out.rendering.mp4")


def test_legacy_project_has_no_editor_timeline():
    from main import _editor_timeline
    loaded, sequence_map = _editor_timeline(Project(name="Legacy"))
    assert loaded is None
    assert sequence_map == {}
