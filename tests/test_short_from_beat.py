import os
import time

from PySide6.QtWidgets import QApplication

from core.ffmpeg_utils import probe
from core.project import Project, Segment, Visual, save_project
from ui.components.timeline_editor import TimelineEditorView


def test_short_renders_from_beat(tmp_path):
    app = QApplication.instance() or QApplication([])
    image = os.path.abspath("acceptance/pilot_5.png")
    audio = os.path.abspath("samples/audio/segment_1.wav")
    if not (os.path.exists(image) and os.path.exists(audio)):
        return
    project = Project(name="short", source_type="comic", source_files=[])
    project.cast = [{"name": "Kael"}]
    project.settings.update({
        "width": 1080, "height": 1920, "fps": 10, "crf": 40,
        "caption_mode": "off"})
    segment = Segment(
        id=1, visual=Visual(type="image", file=image, start=0, end=1),
        analysis="Kael enters", narration="short line")
    segment.audio.file = audio
    segment.audio.duration = 1.0
    project.segments = [segment]
    path = str(tmp_path / "project.json")
    save_project(project, path)

    view = TimelineEditorView(project=project, project_path=path)
    try:
        view.semantic_input.setText("Kael")
        view._find_semantic_shots()
        assert view.semantic_results.count() == 1
        view._open_semantic_shot(view.semantic_results.item(0))
        view._short_from_beat()
        deadline = time.time() + 120
        while time.time() < deadline and getattr(
                view, "_short_worker", None) is not None:
            app.processEvents()
            time.sleep(0.05)
    finally:
        view.close()
        app.processEvents()

    output = tmp_path / "shorts" / "short_beat_1.mp4"
    assert output.exists()
    info = probe(str(output))
    assert info["width"] == 1080
    assert info["height"] == 1920
    assert info["has_audio"] is True
