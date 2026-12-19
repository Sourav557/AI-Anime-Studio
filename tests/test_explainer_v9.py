"""Explainer v9: variety, count safety, packaging."""
from core.explainer.packaging import hook_words, seo_pack
from core.explainer.shot_script import chain_clauses, clause_for_event


def _ev(label, start):
    return {"clip_labels": [label], "start": start, "end": start + 3,
            "shot_start": start, "shot_end": start + 3,
            "actors": [], "objects": [], "action": "", "setting": "",
            "dialogue": ""}


def test_no_repeated_clause_for_same_label():
    clauses = chain_clauses([_ev("rain", i * 10) for i in range(4)])
    bases = [c.split(".")[0] for c in clauses]
    assert len(set(bases)) == 4


def test_count_never_guessed():
    clause = clause_for_event(_ev("two people together", 0))
    assert "two" not in clause.lower()
    ev = _ev("two people together", 0)
    ev["count_verified"] = True
    # verified count may keep explicit phrasing variants
    assert clause_for_event(ev)


def test_variants_differ():
    ev = _ev("face close-up", 0)
    seen = {clause_for_event(ev, variant=v) for v in range(4)}
    assert len(seen) == 4


def test_hook_three_words():
    assert len(hook_words("Where does this lead, and what happens "
                          "when he reaches the old woman?").split()) == 3


def test_seo_from_question_only():
    pack = seo_pack("Hero", "Where does this lead?",
                    [{"clip_labels": ["rain"]}], 42)
    assert "Hero" in pack["title"] and "rain" in pack["tags"]


def test_tiers_gate_publishable():
    from core.explainer.tiers import quality_tier, recommend
    assert quality_tier("ollama", "qwen2.5vl:3b")["tier"] == "draft"
    assert not quality_tier(
        "ollama", "qwen2.5vl:3b")["publishable_without_human_review"]
    assert quality_tier("ollama", "qwen2.5vl:7b")["tier"] == "good"
    assert quality_tier("openai", "gpt-4o")["tier"] == "professional"
    rec = recommend({"gpu": "RTX 4070", "vram_gb": 12})
    assert rec["model"] == "qwen2.5vl:7b"
    rec = recommend({"gpu": "", "vram_gb": 0})
    assert rec["tier"] == "draft"


def test_review_apply_edits_swap_drop():
    from core.explainer.review import apply_review
    import pytest
    seg = {"in": 0, "out": 3, "duration": 3, "shot_id": "s1",
           "shot_start": 0, "shot_end": 5, "transition_seconds": 0.08}
    line = {"text": "Old clause.", "words": 2}
    review = {"approved": False, "alternatives": [
        {"id": "alt1", "start": 50, "end": 54, "shot_id": "s9",
         "shot_start": 48, "shot_end": 56}],
        "shots": [{"clause": "New clause here.", "drop": False,
                   "swap_to": "alt1", "line": dict(line),
                   "segment": dict(seg)}] +
                 [{"clause": f"Clause {i}.", "drop": i == 3,
                   "swap_to": None, "line": dict(line),
                   "segment": dict(seg)} for i in range(4)]}
    with pytest.raises(ValueError):
        apply_review(review)
    review["approved"] = True
    lines, segments = apply_review(review)
    assert len(lines) == 4  # one dropped
    assert lines[0]["text"] == "New clause here."
    assert segments[0]["in"] == 50 and segments[0]["shot_id"] == "s9"
