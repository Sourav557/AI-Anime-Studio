from core.ai.translate import translate_text, translation_operation
from core.project import Project, Segment
from core.semantic.protocol import apply_operation


class FakeProvider:
    def generate_text(self, prompt, system_prompt=None):
        return "HI " + prompt.split("Narration:\n")[-1].strip()

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        raise NotImplementedError


def make_project():
    project = Project(name="trans", source_type="comic", source_files=[])
    project.segments = [
        Segment(id=1, narration="hello"),
        Segment(id=2, narration="goodbye"),
    ]
    return project


def test_translate_text():
    assert translate_text(FakeProvider(), "hello", "Hindi") == "HI hello"


def test_translation_operation_apply_and_undo():
    project = make_project()
    op = translation_operation(project, FakeProvider(), "Hindi")
    assert op.after == {"1": "HI hello", "2": "HI goodbye"}
    apply_operation(project, op)
    assert project.segments[0].narration == "HI hello"
    assert project.segments[0].voice_outdated is True
    apply_operation(project, op.inverse())
    assert project.segments[0].narration == "hello"


def test_translation_can_target_segments():
    project = make_project()
    op = translation_operation(project, FakeProvider(), "Hindi", ["2"])
    assert op.affected == ["2"]
    assert op.after == {"2": "HI goodbye"}
