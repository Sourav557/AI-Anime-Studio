import os

from PySide6.QtWidgets import QApplication

from core.project import Project, Segment, Visual, load_project, save_project
from ui.components.timeline_editor import TimelineEditorView


def test_semantic_apply_survives_save(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "project.json")
    project = Project(name="persist", source_type="comic", source_files=[])
    project.cast = [{"name": "Kael"}]
    project.settings.update({"width": 1080, "height": 1920, "fps": 30})
    project.segments = [Segment(
        id=1,
        visual=Visual(type="image", file=os.path.abspath(
            "acceptance/pilot_5.png"), start=0, end=3),
        analysis="Kael enters the arena", narration="old")]
    save_project(project, path)

    loaded = load_project(path)
    view = TimelineEditorView(project=loaded, project_path=path)
    try:
        view.semantic_input.setText("Kael")
        view._find_semantic_shots()
        assert view.semantic_results.count() == 1
        view._open_semantic_shot(view.semantic_results.item(0))
        view.semantic_narration.setText("new line")
        view._apply_beat_change()
        view.sync_to_project()
        save_project(loaded, path)
    finally:
        view.close()
        app.processEvents()

    restored = load_project(path)
    assert restored.segments[0].analysis == "Kael enters the arena"
    assert restored.segments[0].narration == "new line"
    assert restored.segments[0].voice_outdated is True
