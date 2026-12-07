from core.project import Project, Segment, Visual
from core.semantic.indexer import build_semantic_index
from core.semantic.model import Relation, SemanticIndex, Shot


def test_relation_round_trip_and_neighbors():
    index = SemanticIndex()
    index.add_shot(Shot("a", 0, 1))
    index.add_shot(Shot("b", 1, 2))
    index.add_relation(Relation("r1", "a", "b", "follows"))
    restored = SemanticIndex.from_dict(index.to_dict())
    assert restored.neighbors("a") == ["b"]
    assert restored.relations[0].kind == "follows"


def test_indexer_adds_appears_and_follows_edges():
    project = Project(name="edges", source_type="comic", source_files=[])
    project.cast = [{"name": "Kael"}]
    project.segments = [
        Segment(id=1, visual=Visual(type="image", file="a", start=0, end=1),
                analysis="Kael enters"),
        Segment(id=2, visual=Visual(type="image", file="b", start=1, end=2),
                analysis="Kael waits"),
    ]
    index = build_semantic_index(project)
    kinds = {relation.kind for relation in index.relations}
    assert {"appears_in", "follows", "contains"} <= kinds
    assert index.neighbors("kael")
