"""Pipeline runner dispatch without Qt."""
import pytest

from core.pipeline import runner
from core.project import Project, Segment, Visual


def _project():
    project = Project(name="Runner")
    project.segments = [Segment(
        id=1, visual=Visual(type="clip", file="samples/test.mp4",
                            start=0.0, end=2.0))]
    return project


def test_unknown_task_raises():
    with pytest.raises(ValueError, match="Unknown pipeline task"):
        runner.run_task(_project(), "nope")


def test_render_only_uses_canonical_render(monkeypatch):
    calls = {}
    monkeypatch.setattr(
        runner, "render_project_video",
        lambda project, output, **kw: calls.update(
            project=project.name, output=output))
    monkeypatch.setattr(runner, "save_project", lambda *args: None)
    message = runner.run_task(_project(), "render_only", "out.mp4")
    assert calls == {"project": "Runner", "output": "out.mp4"}
    assert "out.mp4" in message


def test_voice_requires_approved_script():
    with pytest.raises(ValueError, match="Approve the script"):
        runner.run_task(_project(), "voice")
