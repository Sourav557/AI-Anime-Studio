import os

from core.editor.versions import VersionStore
from core.project import Project, Segment, Visual


def test_version_create_list_and_load(tmp_path):
    project = Project(name="versions", source_type="comic", source_files=[])
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="a.jpg", start=0, end=1),
        narration="old")]
    path = str(tmp_path / "project.json")
    store = VersionStore(path)
    first = store.create(project, "before edit")
    project.segments[0].narration = "new"
    second = store.create(project, "after edit")

    items = store.list()
    assert [item["id"] for item in items] == [second["id"], first["id"]]
    assert store.payload(first["id"])["segments"][0]["narration"] == "old"
    assert store.payload(second["id"])["segments"][0]["narration"] == "new"


def test_duplicate_content_is_stable(tmp_path):
    project = Project(name="versions", source_type="comic", source_files=[])
    project.segments = [Segment(id=1)]
    store = VersionStore(str(tmp_path / "project.json"))
    first = store.create(project)
    second = store.create(project)
    assert first["hash"] == second["hash"]
    assert first["id"] != second["id"]
