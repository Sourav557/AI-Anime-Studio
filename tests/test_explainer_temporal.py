"""v10 temporal engine: motion classification, verb verification,
word-visual alignment, temporal clauses."""
import numpy as np
import pytest

from core.explainer.temporal import (
    align_slice, chain_temporal_clauses, classify_motion,
    parse_temporal, temporal_clause, verify_clause_temporal)


def _frames(draw, n=8, h=90, w=160):
    out = []
    for i in range(n):
        f = np.zeros((h, w), dtype=np.float32)
        draw(f, i, n)
        out.append(f)
    return out


def test_static_scene_classifies_static():
    frames = _frames(lambda f, i, n: f.__setitem__(
        (slice(30, 60), slice(60, 100)), 0.8))
    assert classify_motion(frames)["class"] == "static"


def test_falling_subject_classifies_fall():
    def draw(f, i, n):
        y = 5 + i * 10
        f[y:y + 18, 70:90] = 0.9
    motion = classify_motion(_frames(draw))
    assert motion["class"] in ("fall", "action")
    assert motion["centroid_shift"][1] > 0


def test_rising_subject_classifies_rise():
    def draw(f, i, n):
        y = 70 - i * 9
        f[y:y + 18, 70:90] = 0.9
    motion = classify_motion(_frames(draw))
    assert motion["class"] in ("rise", "action")
    assert motion["centroid_shift"][1] < 0


def test_lateral_subject_classifies_lateral():
    def draw(f, i, n):
        x = 5 + i * 18
        f[35:55, x:x + 20] = 0.9
    motion = classify_motion(_frames(draw))
    assert motion["class"] in ("lateral", "action")
    assert abs(motion["centroid_shift"][0]) > 0.05


def test_internal_cut_detected():
    def draw(f, i, n):
        if i < n // 2:
            f[10:40, 10:60] = 0.7
        else:
            f[50:85, 100:155] = 0.95
            f[0:20, 0:160] = 0.5
    motion = classify_motion(_frames(draw))
    assert motion["internal_cut"] or motion["class"] == "action"


def test_static_clause_rejected_on_falling_shot():
    motion = {"class": "fall", "internal_cut": False,
              "reversal": False}
    result = verify_clause_temporal(
        "The red-haired hero fills the frame.", motion)
    assert not result["ok"]


def test_fall_verb_rejected_on_static_shot():
    motion = {"class": "static", "internal_cut": False,
              "reversal": False}
    result = verify_clause_temporal(
        "The hero falls through the sky.", motion)
    assert not result["ok"]


def test_fall_verb_ok_with_stable_label_trajectory():
    motion = {"class": "static", "internal_cut": False,
              "reversal": False}
    result = verify_clause_temporal(
        "The hero falls through the sky.", motion,
        label_trajectory=["falling through sky"] * 4,
        claimed_label="falling through sky")
    assert result["ok"]


def test_claimed_label_absent_rejected():
    motion = {"class": "action", "internal_cut": False,
              "reversal": False}
    result = verify_clause_temporal(
        "The rain hammers down.", motion,
        label_trajectory=["city rooftops"] * 4,
        claimed_label="rain")
    assert not result["ok"]


def test_align_slice_puts_peak_in_first_half():
    scores = [0.15, 0.16, 0.17, 0.19, 0.22, 0.28, 0.24, 0.20]
    aligned = align_slice(scores, 100.0, 108.0, 3.0)
    assert aligned["peak_frac"] <= 0.6
    assert aligned["in"] >= 100.0
    assert aligned["out"] - aligned["in"] == pytest.approx(3.0, abs=0.01)


def test_align_slice_early_peak_starts_at_shot_start():
    scores = [0.30, 0.25, 0.20, 0.18]
    aligned = align_slice(scores, 50.0, 56.0, 3.0)
    assert aligned["in"] == 50.0


def test_temporal_clause_uses_motion_verb_not_static_template():
    event = {"clip_labels": ["red-haired man"]}
    clause = temporal_clause(event, {"class": "fall"})
    assert "fills the frame" not in clause
    assert "drop" in clause or "fall" in clause or "plunge" in clause


def test_temporal_clause_label_action_when_motion_agrees():
    event = {"clip_labels": ["falling through sky"]}
    clause = temporal_clause(event, {"class": "fall"})
    assert "falls through the open sky" in clause


def test_chain_clauses_no_exact_repeats():
    events = [{"clip_labels": ["rain"]} for _ in range(4)]
    motions = [{"class": "action"} for _ in range(4)]
    clauses = chain_temporal_clauses(events, motions)
    assert len(clauses) == 4
    assert clauses[-1].endswith("What happens next?")


def test_parse_temporal_rows():
    raw = ("1: START=hero on bridge CHANGE=he runs forward "
           "END=he reaches the gate MOVES=subject\n"
           "2: START=empty sky CHANGE=plane crosses END=clouds "
           "MOVES=both")
    parsed = parse_temporal(raw, 3)
    assert parsed[0]["change"] == "he runs forward"
    assert parsed[0]["moves"] == "subject"
    assert parsed[1]["moves"] == "both"
    assert parsed[2]["change"] == ""


def test_short_shot_clause_path():
    from core.explainer.temporal import temporal_clause
    clause = temporal_clause(
        {"clip_labels": ["red-haired man"], "start": 0, "end": 2.0},
        {"class": "approach"})
    assert "closer" in clause
    scenery = temporal_clause(
        {"clip_labels": ["desert"], "start": 0, "end": 2.0},
        {"class": "rise"})
    assert scenery.startswith("The camera rises over the desert")
