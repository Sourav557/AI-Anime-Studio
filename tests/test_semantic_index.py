from core.semantic import Beat, Entity, Evidence, SemanticIndex, Shot


def test_entity_and_shot_queries():
    index = SemanticIndex()
    index.add_entity(Entity("hero", "Kael", "character"))
    index.add_shot(Shot("s1", 0.0, 2.0, ["hero"], "enters",
                        [Evidence("ep1.mp4", 0.0, 2.0, 0.9)]))
    index.add_shot(Shot("s2", 2.0, 4.0, [], "empty arena"))
    assert [shot.id for shot in index.shots_at(1.0)] == ["s1"]
    assert [shot.id for shot in index.shots_for_entity("hero")] == ["s1"]


def test_round_trip_preserves_evidence():
    index = SemanticIndex()
    index.add_entity(Entity("hero", "Kael"))
    index.add_shot(Shot("s1", 1.0, 3.0, ["hero"], "fight",
                        [Evidence("ep1.mp4", 1.0, 3.0, 0.75)]))
    index.beats.append(Beat("b1", ["s1"], "duel", "tension"))
    restored = SemanticIndex.from_dict(index.to_dict())
    assert restored.entities["hero"].name == "Kael"
    assert restored.shots[0].evidence[0].confidence == 0.75
    assert restored.beats[0].summary == "duel"


def test_shots_sorted_by_time():
    index = SemanticIndex()
    index.add_shot(Shot("late", 5.0, 6.0))
    index.add_shot(Shot("early", 0.0, 1.0))
    assert [shot.id for shot in index.shots] == ["early", "late"]
