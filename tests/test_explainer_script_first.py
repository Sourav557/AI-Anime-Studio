"""v12 script-first: story script, footage search, rewrite/drop."""
import pytest

from core.ai.characters import parse_character_bible
from core.explainer.script_first import (assign_footage,
                                        story_inputs,
                                        write_story_script)

SYNOPSIS = (
    "Sintel crosses a frozen desert searching for Scales, the baby "
    "dragon she once rescued and lost. Years earlier she found the "
    "wounded dragon and nursed it back to health. They became "
    "inseparable, playing together every day. Then a huge adult "
    "dragon snatched Scales away into the sky. Sintel refuses to "
    "give up and journeys through mountains and villages. She "
    "fights strangers who stand in her way. At last she reaches a "
    "cave where a grown dragon guards its young. She attacks, "
    "believing it stole Scales from her. But the dragon she kills "
    "was Scales, grown up while she searched. Her reflection "
    "reveals she is no longer the girl who lost him.")


def test_no_story_inputs_refuses():
    assert not story_inputs([], "")["has_story"]
    with pytest.raises(ValueError, match="story inputs"):
        write_story_script([], "", [])


def test_synopsis_becomes_arc_script():
    bible = parse_character_bible("Sintel: young woman with staff; "
                                  "Scales: baby dragon")
    lines = write_story_script([], SYNOPSIS, bible, series="Sintel")
    assert 8 <= len(lines) <= 14
    assert lines[0]["role"] == "hook"
    assert lines[-1]["role"] == "cliffhanger"
    assert any("Sintel" in l["text"] for l in lines)
    words = sum(len(l["text"].split()) for l in lines)
    assert 100 <= words <= 175
    # Visual queries carry descriptors, not names CLIP cannot know.
    assert all("Sintel" not in l["visual_query"] for l in lines)


class FakeVerifier:
    available = True

    def __init__(self, table):
        self.table = table  # {(keyframe, query_substr): score}

    def similarity(self, image_paths, texts):
        out = []
        for path in image_paths:
            row = []
            for text in texts:
                score = 0.15
                for (kf, sub), val in self.table.items():
                    if kf == path and sub in text:
                        score = val
                row.append(score)
            out.append(row)
        return out


def _shots(n=10):
    return [{"id": f"s{i}", "start": i * 10.0, "end": i * 10.0 + 6,
             "keyframe": f"k{i}.jpg", "keyframe_time": i * 10 + 3,
             "motion": 0.1, "dialogue": ""} for i in range(n)]


def test_footage_search_story_order():
    lines = [{"text": "Sintel crosses the desert searching.",
              "visual_query": "desert search", "role": "hook"},
             {"text": "A dragon snatches Scales away.",
              "visual_query": "dragon snatch", "role": "escalation"},
             {"text": "She reaches the dark cave at last.",
              "visual_query": "dark cave", "role": "climax"}]
    verifier = FakeVerifier({("k1.jpg", "desert"): 0.30,
                             ("k5.jpg", "dragon"): 0.31,
                             ("k8.jpg", "cave"): 0.29,
                             # Tempting but out of order:
                             ("k0.jpg", "cave"): 0.32})
    got = assign_footage(lines, _shots(), verifier, 100.0)
    starts = [g["shot"]["start"] for g in got]
    assert starts == sorted(starts)
    assert [g["shot"]["id"] for g in got] == ["s1", "s5", "s8"]
    assert not any(g["weak"] for g in got)


def test_weak_line_flagged_for_rewrite_or_drop():
    lines = [{"text": "A spaceship lands on the moon.",
              "visual_query": "spaceship moon", "role": "setup"}]
    got = assign_footage(lines, _shots(), FakeVerifier({}), 100.0)
    assert got[0]["weak"] is True
    assert got[0]["clip"] < 0.185
