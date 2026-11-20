"""Director Pass hook selection."""
from core.director import apply_director_pass, hook_candidates
from core.project import Project, Segment, Visual


def _segment(segment_id, narration, score=0.0):
    return Segment(
        id=segment_id,
        visual=Visual(type="clip", file="samples/test.mp4",
                      start=0.0, end=2.0),
        narration=narration, hook_score=score)


def test_director_pass_moves_strong_hook_first():
    project = Project(name="Director")
    project.settings["director_pass"] = True
    project.segments = [
        _segment(1, "A quiet morning in the archive.", 2.0),
        _segment(2, "The secret traitor exposes the king!", 9.0),
    ]
    report = apply_director_pass(project)
    assert report["applied"] is True
    assert project.segments[0].id == 2
    assert report["moved"] is True
    assert "stakes" in " ".join(report["hook_reasons"])


def test_director_pass_can_be_disabled():
    project = Project(name="Director")
    project.segments = [_segment(1, "A secret betrayal!", 9.0)]
    report = apply_director_pass(project)
    assert report["applied"] is False
    assert project.segments[0].id == 1


def test_hook_candidates_skip_intro_text():
    project = Project(name="Director")
    project.segments = [
        _segment(1, "Channel intro and subscribe!", 9.0),
        _segment(2, "The hidden king returns.", 3.0),
    ]
    candidates = hook_candidates(project)
    assert candidates[0]["segment_id"] == 2
