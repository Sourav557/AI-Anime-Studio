"""Tests for the deterministic frame-quality critic fallback."""
from core.agent.heuristic import critique_heuristic


def test_heuristic_critic_scores_frames():
    result = critique_heuristic([
        "samples/comic_pages/page_1.jpg",
        "samples/comic_pages/page_1_draw_2.jpg",
    ], {"duration": 1})
    assert result.backend == "heuristic"
    assert result.weighted >= 0
    assert result.verdict in ("pass", "revise")
