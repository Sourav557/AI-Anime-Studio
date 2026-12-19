"""CLIP independent verification (v6): veto, opening sync, craft."""
from core.explainer.clip_verify import (content_free_issues, score_line,
                                        verify_facts)
from core.explainer.consensus import (consensus_facts,
                                      narration_from_consensus,
                                      select_verified_beats)
from tests.test_explainer_consensus import _candidate, facts


class FakeVerifier:
    """Deterministic CLIP stand-in: device frames score device."""
    available = True
    error = ""

    def label_scores(self, frame_paths, labels):
        out = {}
        for label in labels:
            base = 0.30 if label in ("device", "device close-up",
                                     "face close-up") else 0.18
            out[label] = [base] * len(frame_paths)
        return out

    def similarity(self, frame_paths, texts):
        return [[0.26 if "device" in t else 0.17 for t in texts]
                for _ in frame_paths]


def test_clip_vetoes_city_over_device_closeup():
    result = verify_facts(
        FakeVerifier(), ["a.jpg", "b.jpg", "c.jpg"],
        {"people": "1", "subject": "man", "action": "standing",
         "setting": "city", "object": "none"})
    assert result["facts"]["setting"] == "unknown"
    assert any("setting:city vetoed" in v for v in result["vetoed"])


def test_clip_unavailable_never_passes_silently():
    class Down(FakeVerifier):
        available = False
    result = verify_facts(Down(), ["a.jpg"], {"setting": "city"})
    assert result["available"] is False
    scored = score_line(Down(), ["a.jpg"], "anything")
    assert scored["available"] is False and scored["mean"] is None


def test_opening_frame_must_match_line():
    scored = score_line(FakeVerifier(), ["a.jpg", "b.jpg"],
                        "The hero stands still in the city.")
    assert scored["passes"] is False
    scored = score_line(FakeVerifier(), ["a.jpg", "b.jpg"],
                        "A glowing device fills the frame.")
    assert scored["passes"] is True
    assert scored["opening"] == 0.26


def test_content_free_lines_rejected():
    assert content_free_issues("Then, the hero is in the city.")
    assert content_free_issues(
        "And then, the hero is in the open landscape.")
    assert not content_free_issues(
        "The hero falls through the night sky.")
    assert not content_free_issues(
        "A glowing circular device fills the frame.")


def test_narration_uses_clip_concrete_detail():
    consensus = consensus_facts(
        facts(action="unknown", setting="unknown", object="device"),
        facts(action="unknown", setting="unknown", object="device"))
    line = narration_from_consensus(
        consensus, role="hook",
        clip_labels=["glowing circular device"])
    assert "glowing circular device" in line
    assert "is in the city" not in line
    assert line.endswith("?")


def test_beat_pool_discards_clip_failures():
    pool = [_candidate("a", 0, 0.9), _candidate("b", 30, 0.9),
            _candidate("c", 60, 0.9), _candidate("d", 90, 0.9)]
    pool[1]["clip_pass"] = False
    chosen = select_verified_beats(pool, 3, 120.0,
                                   min_confidence=0.45)
    assert "b" not in [c["shot"]["id"] for c in chosen]
