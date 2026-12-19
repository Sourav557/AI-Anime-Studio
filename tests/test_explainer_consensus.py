"""Consensus Engine v5: verified facts, closed vocab, beat pool."""
from core.explainer.consensus import (
    candidate_score, closed_vocab_issues, consensus_facts,
    facts_from_description, measured_wpm, model_advice,
    narration_from_consensus, parse_checklist, select_verified_beats,
    tempo_factor)


def facts(**kw):
    base = {"people": "1", "subject": "man", "action": "standing",
            "setting": "city", "object": "none", "clear": "yes"}
    base.update(kw)
    return base


def test_parse_checklist_closed_vocab():
    parsed = parse_checklist(
        "PEOPLE: 1\nSUBJECT: girl\nACTION: standing\n"
        "SETTING: city\nOBJECT: shield\nCLEAR: yes")
    assert parsed["people"] == "1"
    assert parsed["subject"] == "unknown"   # girl not in vocab
    assert parsed["object"] == "unknown"    # shield not in vocab
    assert parsed["action"] == "standing"


def test_consensus_keeps_only_agreed_facts():
    result = consensus_facts(
        facts(), facts(subject="woman", object="glowing object"))
    assert result["facts"]["action"] == "standing"
    assert result["facts"]["subject"] == "person"  # neutral degrade
    assert result["facts"]["object"] == "unknown"  # disagreement
    assert result["disagreements"]
    assert 0 < result["confidence"] < 1


def test_consensus_full_agreement_high_confidence():
    result = consensus_facts(facts(), facts())
    assert result["confidence"] >= 0.95
    assert not result["disagreements"]


def test_single_source_facts_contribute_nothing():
    unknown = {k: "unknown" for k in
               ("people", "subject", "action", "setting", "object")}
    unknown["clear"] = "no"
    result = consensus_facts(facts(), unknown)
    assert result["confidence"] == 0.0
    assert all(v == "unknown" for v in result["facts"].values())


def test_hallucinated_description_cross_check():
    # v4 failure: "girl raises her glowing shield" vs checklist truth
    claimed = facts_from_description(
        "The girl raises her glowing shield in combat")
    truth = parse_checklist(
        "PEOPLE: 1 SUBJECT: man ACTION: standing SETTING: city "
        "OBJECT: none CLEAR: yes")
    result = consensus_facts(claimed, truth)
    assert result["facts"]["subject"] == "person"
    assert result["facts"]["object"] == "unknown"
    line = narration_from_consensus(result)
    assert "shield" not in line and "girl" not in line
    assert closed_vocab_issues(
        "The girl raises her shield.", result)


def test_narration_closed_vocab_roles():
    consensus = consensus_facts(
        facts(action="holding", object="glowing object"),
        facts(action="holding", object="glowing object"))
    hook = narration_from_consensus(consensus, role="hook")
    assert "glowing object" in hook and hook.endswith("?")
    end = narration_from_consensus(consensus, role="cliffhanger")
    assert end.endswith("What happens next?")


def _candidate(shot_id, start, confidence, importance=0.5):
    return {"shot": {"id": shot_id, "start": start, "end": start + 5,
                     "duration": 5.0, "importance": importance,
                     "brightness": 0.5, "motion": 0.2},
            "consensus": {"confidence": confidence,
                          "facts": {}, "disagreements": []}}


def test_beat_pool_discards_unverified():
    pool = [_candidate("a", 0, 0.9), _candidate("b", 10, 0.2),
            _candidate("c", 30, 0.8), _candidate("d", 60, 0.85),
            _candidate("e", 90, 0.1)]
    chosen = select_verified_beats(pool, 3, 100.0,
                                   min_confidence=0.45)
    ids = [c["shot"]["id"] for c in chosen]
    assert "b" not in ids and "e" not in ids
    assert ids == sorted(ids, key=lambda i: pool[
        [c["shot"]["id"] for c in pool].index(i)]["shot"]["start"])


def test_candidate_score_confidence_dominates():
    shot = _candidate("a", 0, 0.9)["shot"]
    assert candidate_score(shot, {"confidence": 0.9}) > \
        candidate_score(shot, {"confidence": 0.2})


def test_tempo_factor_targets_150wpm():
    assert tempo_factor(20, 6.0) == 0.75      # 200 wpm -> slow
    assert tempo_factor(15, 6.0) == 1.0       # 150 wpm untouched
    assert measured_wpm(20, 8.0) == 150.0


def test_model_advice_warns_3b():
    advice = model_advice(["qwen2.5vl:3b", "moondream:latest"],
                          current="qwen2.5vl:3b")
    assert advice["warning"]
    assert "7b" in advice["recommended"]
