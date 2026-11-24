from core.project import Audio, Project, Segment, Visual
from core.quality.pipeline import pipeline_progress


def test_pipeline_marks_media_script_voice():
    project = Project(name="p", source_type="comic", source_files=[])
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="a.jpg", start=0, end=1),
        narration="Ji-u runs.", audio=Audio(file="a.wav", duration=1))]
    states = dict(pipeline_progress(project))
    assert states["Ingest"] == "done"
    assert states["Script"] == "done"
    assert states["Voice"] == "pending"
    assert states["Export"] == "pending"
