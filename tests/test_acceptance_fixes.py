"""Regression tests for acceptance-run fixes."""
from core.editor.model import Timeline, TimelineClip
from core.project import Project


def test_canonical_render_uses_editor_renderer(monkeypatch):
    import cli
    calls = {}

    def fake_render(timeline, output, settings, sequence_map=None):
        calls["clips"] = len(timeline.clips)
        calls["output"] = output
        calls["sequences"] = len(sequence_map or {})

    monkeypatch.setattr(cli, "render_timeline", fake_render)
    project = Project(name="Canonical")
    timeline = Timeline(name="Sequence 01")
    timeline.add(TimelineClip("samples/test.mp4", 0, 2))
    project.settings["sequences"] = {
        "seq1": {"name": "Sequence 01", "timeline": timeline.to_dict()}}
    project.settings["active_sequence"] = "seq1"
    cli._canonical_render(project, "out.mp4")
    assert calls == {"clips": 1, "output": "out.mp4", "sequences": 1}


def test_av_compatibility_shim_is_idempotent():
    from core.transcribe import _ensure_av_compatibility
    _ensure_av_compatibility()
    _ensure_av_compatibility()
