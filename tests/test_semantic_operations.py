import pytest

from core.project import Project, Segment, Visual
from core.semantic import Beat, Entity, SemanticIndex, Shot
from core.semantic.operations import (
    beats_by_emotion, find_entity_shots, replace_beat_narration,
    shots_between,
)


def make_index():
    index = SemanticIndex()
    index.add_entity(Entity("kael", "Kael"))
    index.add_shot(Shot("shot_1", 0.0, 2.0, ["kael"], "enters"))
    index.add_shot(Shot("shot_2", 2.0, 4.0, [], "waits"))
    index.beats.append(Beat("b1", ["shot_1"], "entrance", "tension"))
    return index


def test_entity_and_range_queries():
    index = make_index()
    assert [shot.id for shot in find_entity_shots(index, "Kael")] == ["shot_1"]
    assert [shot.id for shot in shots_between(index, 1.0, 3.0)] == [
        "shot_1", "shot_2"]
    assert [beat.id for beat in beats_by_emotion(index, "tension")] == ["b1"]


def test_replace_beat_narration_and_inverse():
    index = make_index()
    project = Project(name="x", source_type="comic", source_files=[])
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file="p.jpg", start=0, end=2),
        narration="old")]
    change = replace_beat_narration(project, index, "b1", "new")
    assert project.segments[0].narration == "new"
    assert change.affected == ["1"]
    inverse = change.inverse()
    replace_beat_narration(project, index, "b1", inverse.after["1"])
    assert project.segments[0].narration == "old"
    assert inverse.after["1"] == "old"


def test_unknown_beat_raises():
    with pytest.raises(KeyError):
        replace_beat_narration(
            Project(name="x", source_type="comic", source_files=[]),
            make_index(), "missing", "text")
