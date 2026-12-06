from core.project import Project, Segment, Visual, save_project
from core.semantic.episode_index import EpisodeIndex


def make_project(tmp_path, name, segment_id=1):
    project = Project(name=name, source_type="comic", source_files=[])
    project.cast = [{"name": "Kael"}]
    project.segments = [Segment(
        id=segment_id,
        visual=Visual(type="image", file="a.jpg", start=0, end=2),
        analysis="Kael enters the arena", narration="line")]
    path = str(tmp_path / f"{name}.json")
    save_project(project, path)
    return path


def test_index_and_search_entity(tmp_path):
    path = make_project(tmp_path, "episode1")
    index = EpisodeIndex(str(tmp_path / "index.sqlite"))
    index.index_project(path)
    results = index.search_entity("Kael")
    assert len(results) == 1
    assert results[0]["project"] == "episode1"
    assert results[0]["start"] == 0.0
    assert results[0]["end"] == 2.0
    index.close()


def test_search_beats_and_reindex(tmp_path):
    path = make_project(tmp_path, "episode2")
    index = EpisodeIndex(str(tmp_path / "index.sqlite"))
    index.index_project(path)
    index.index_project(path)
    assert len(index.projects()) == 1
    beats = index.search_beats("arena")
    assert len(beats) == 1
    index.close()
