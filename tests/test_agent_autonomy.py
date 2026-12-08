"""Autonomy confidence gates and escalation."""
from types import SimpleNamespace

from core.agent.autonomy import assess


def _result(errors=0, changes=2, candidates=None):
    return SimpleNamespace(
        issues=[{"severity": "error", "message": "x"}] * errors,
        changes=["change"] * changes,
        candidate_scores=candidates or [])


def test_confident_clean_edit_is_autonomous():
    decision = assess(_result(), provider_name="deepseek", clip_count=100,
                      qc_ok=True)
    assert decision.auto
    assert decision.confidence >= 0.75


def test_execution_error_blocks_autonomy():
    decision = assess(_result(errors=1), provider_name="deepseek")
    assert not decision.auto
    assert any("execution" in reason for reason in decision.reasons)


def test_mock_provider_and_bad_qc_block_autonomy():
    assert not assess(_result(), provider_name="mock").auto
    assert not assess(_result(), provider_name="deepseek", qc_ok=False).auto


def test_close_candidates_require_review():
    decision = assess(
        _result(candidates=[{"score": 8.0}, {"score": 7.9}]),
        provider_name="deepseek")
    assert not decision.auto
    assert any("too close" in reason for reason in decision.reasons)


def test_scope_guard_blocks_massive_edit():
    decision = assess(_result(changes=50), provider_name="deepseek",
                      clip_count=100)
    assert not decision.auto
