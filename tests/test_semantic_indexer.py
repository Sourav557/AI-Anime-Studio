import os
import tempfile

from core.project import Project, Segment, Visual, load_project, save_project
from core.semantic.indexer import (
    build_semantic_index, load_semantic_index, store_semantic_index,
)


def sample_project():
    project = Project(name="semantic", source_type="comic", source_files=[])
    project.cast = [type("Cast", (), {
        "name": "Kael", "description": "hero"})()]
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="panel.jpg", start=0, end=2),
        analysis="Kael enters the arena",
        narration="The hero steps in.")]
    return project


def test_build_index_links_entity_and_evidence():
    project = sample_project()
    index = build_semantic_index(project)
    assert "kael" in index.entities
    assert index.shots[0].entity_ids == ["kael"]
    assert index.shots[0].evidence[0].source == "panel.jpg"
    assert index.beats


def test_index_persists_in_project_json():
    project = sample_project()
    store_semantic_index(project, build_semantic_index(project))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "project.json")
        save_project(project, path)
        restored = load_project(path)
    index = load_semantic_index(restored)
    assert "kael" in index.entities
    assert index.shots[0].description == "Kael enters the arena"
