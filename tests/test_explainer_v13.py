"""v13: multi-shot story lines, script craft, abstract concretize."""
from core.ai.characters import parse_character_bible
from core.explainer.script_first import (assign_footage, is_abstract,
    polish_script, score_script, split_phrases, write_story_script)
from tests.test_explainer_script_first import FakeVerifier, SYNOPSIS, _shots


def test_phrase_boundaries():
    parts = split_phrases(
        "Sintel crosses a frozen desert, searching for Scales, "
        "the baby dragon she lost.", 3)
    assert len(parts) == 3
    assert " ".join(parts).split() == (
        "Sintel crosses a frozen desert, searching for Scales, "
        "the baby dragon she lost.").split()


def test_polish_present_tense_and_cliffhanger_question():
    lines = polish_script([
        {"role": "hook", "text": "Sintel crossed the desert."},
        {"role": "cliffhanger", "text": "She found Scales."}])
    assert "crosses" in lines[0]["text"]
    assert lines[-1]["text"].endswith("?")
    assert lines[0]["performance"]["pause_after"] > 0


def test_script_score_flags_plain_script():
    plain = [{"text": "A girl walks through snow today now."},
             {"text": "A dragon flies over hills today now."},
             {"text": "She walks through a village today now."},
             {"text": "She ends in a cave today now here."}]
    crafted = [{"text": "Can she find the dragon she lost?"},
               {"text": "But the journey grows harder every day, "
                         "and strangers block her path."},
               {"text": "Then, in the cave, she attacks."},
               {"text": "The dragon was Scales. What happens next?"}]
    assert score_script(crafted)["score"] > score_script(plain)["score"]
    assert "cliffhanger_no_question" in score_script(plain)["flaws"]


def test_abstract_line_gets_concrete_visual_query():
    assert is_abstract("Her reflection reveals the truth.")
    bible = parse_character_bible("Sintel: young woman with staff")
    lines = write_story_script([], SYNOPSIS, bible, series="Sintel")
    abstract = [l for l in lines if l.get("abstract")]
    assert abstract
    assert "face" in abstract[0]["visual_query"]
    assert lines[-1]["text"].endswith("?")


def test_multishot_candidates_in_story_window():
    lines = [{"text": "Sintel crosses the desert searching.",
              "visual_query": "desert search", "role": "hook"},
             {"text": "She reaches the dark cave at last.",
              "visual_query": "dark cave", "role": "climax"}]
    verifier = FakeVerifier({("k1.jpg", "desert"): 0.30,
                             ("k2.jpg", "desert"): 0.28,
                             ("k3.jpg", "desert"): 0.27,
                             ("k4.jpg", "desert"): 0.10,
                             ("k8.jpg", "cave"): 0.29})
    got = assign_footage(lines, _shots(), verifier, 100.0)
    cands = got[0]["candidates"]
    assert [c["shot"]["id"] for c in cands] == ["s2", "s3"]
    assert all(c["clip"] >= 0.20 for c in cands)
