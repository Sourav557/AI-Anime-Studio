"""v11: camera/subject disambiguation, label safety, coverage,
rubric recalibration, best-of inputs."""
import numpy as np

from core.explainer.clip_verify import assess_labels
from core.explainer.shot_script import effective_story_end
from core.explainer.temporal import (chain_temporal_clauses,
                                     classify_motion, temporal_clause,
                                     verify_clause_temporal)


def _frames(draw, n=8, h=90, w=160):
    out = []
    for i in range(n):
        f = np.zeros((h, w), dtype=np.float32)
        draw(f, i)
        out.append(f)
    return out


def test_lone_subject_is_not_camera():
    motion = classify_motion(_frames(
        lambda f, i: f.__setitem__(
            (slice(5 + i * 10, 23 + i * 10), slice(70, 90)), 0.9)))
    assert motion["mover"] in ("subject", "both", "ambiguous")
    assert motion["class"] in ("fall", "action")


def test_uniform_background_shift_is_camera():
    def draw(f, i):
        # textured background translating uniformly = pan
        for x in range(0, 160, 16):
            f[:, (x + i * 4) % 160:(x + i * 4) % 160 + 6] = 0.6
        f[::12, :] = 0.3
    motion = classify_motion(_frames(draw))
    assert motion["mover"] in ("camera", "both", "ambiguous")


def test_camera_verb_rejected_when_subject_moves():
    motion = {"class": "action", "mover": "subject",
              "internal_cut": False, "reversal": False}
    assert not verify_clause_temporal(
        "The camera pans across the desert.", motion)["ok"]


def test_subject_verb_rejected_when_camera_moves():
    motion = {"class": "camera_pan", "mover": "camera",
              "internal_cut": False, "reversal": False}
    assert not verify_clause_temporal(
        "The hero slides past.", motion)["ok"]


def test_ambiguous_motion_gets_neutral_clause():
    clause = temporal_clause(
        {"clip_labels": ["red-haired man"]},
        {"class": "action", "mover": "ambiguous"})
    assert "caught in the movement" in clause


def test_risky_low_margin_label_falls_back():
    a = assess_labels([{"label": "large machine", "score": 0.24,
                        "margin": 0.003}])
    assert a["safe_label"] != "large machine"
    assert not a["clip_only_ok"]


def test_strong_margin_label_clip_only_ok():
    a = assess_labels([{"label": "dragon", "score": 0.27,
                        "margin": 0.03}])
    assert a["safe_label"] == "dragon" and a["clip_only_ok"]


def test_orange_flicker_is_fire_not_glowing_object():
    a = assess_labels(
        [{"label": "holding glowing object", "score": 0.25,
          "margin": 0.01}], negatives={"campfire": 0.24},
        colors={"orange_frac": 0.10})
    assert a["safe_label"] == "fire"


def test_market_negative_beats_machine():
    a = assess_labels(
        [{"label": "large machine", "score": 0.24, "margin": 0.02}],
        negatives={"market stalls": 0.26})
    assert a["safe_label"] == "village"


def test_credits_tail_excluded_from_story_end():
    shots = [{"start": 700, "end": 744},
             {"start": 744, "end": 888}]
    assert effective_story_end(shots, 888) == 744
    assert effective_story_end(shots[:1], 744) == 744


def test_hook_not_truncated_predicate():
    events = [{"clip_labels": ["red-haired man"]},
              {"clip_labels": ["rain"]}]
    motions = [{"class": "approach", "mover": "subject"},
               {"class": "action", "mover": "subject"}]
    clauses = chain_temporal_clauses(events, motions,
                                     question="Where does this lead?")
    assert "as it." not in clauses[0]
    assert "from." not in clauses[0]
