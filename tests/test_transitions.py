"""Tests for the transition registry, story grammar, and xfade chains."""
import re

import pytest

from core.render.transitions import (
    TRANSITIONS, build_acrossfade_chain, build_xfade_chain,
    choose_transition, normalize_transition, resolve_transitions,
)

# FFmpeg xfade transition names (ffmpeg -h filter=xfade).
KNOWN_XFADE = {
    "custom", "fade", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown", "circlecrop",
    "rectcrop", "distance", "fadeblack", "fadewhite", "radial",
    "smoothleft", "smoothright", "smoothup", "smoothdown", "circleopen",
    "circleclose", "vertopen", "vertclose", "horzopen", "horzclose",
    "dissolve", "pixelize", "diagtl", "diagtr", "diagbl", "diagbr",
    "hlslice", "hrslice", "vuslice", "vdslice", "hblur", "fadegrays",
    "wipetl", "wipetr", "wipebl", "wipebr", "squeezeh", "squeezev",
    "zoomin", "fadefast", "fadeslow", "hlwind", "hrwind", "vuwind",
    "vdwind", "coverleft", "coverright", "coverup", "coverdown",
    "revealleft", "revealright", "revealup", "revealdown",
}

EXPECTED = {
    "cut", "dissolve", "fadeblack", "dipblack", "flash",
    "slideleft", "slideright", "slideup", "slidedown",
    "wipeleft", "wiperight", "wipeup", "wipedown",
    "zoomin", "whip", "circleopen",
}


def test_registry_covers_expected_transitions():
    assert EXPECTED <= set(TRANSITIONS)


def test_registry_xfade_names_are_real_ffmpeg_transitions():
    for name, spec in TRANSITIONS.items():
        assert spec.name == name
        assert spec.description and spec.story_use
        if name == "cut":
            assert spec.xfade is None
            assert spec.default_duration == 0.0
        else:
            assert spec.xfade in KNOWN_XFADE, name
            assert 0.0 < spec.default_duration <= 1.0


def test_registry_specific_mappings():
    assert TRANSITIONS["dissolve"].xfade == "fade"
    assert TRANSITIONS["flash"].xfade == "fadewhite"
    assert TRANSITIONS["whip"].xfade == "smoothleft"
    assert TRANSITIONS["dipblack"].xfade == "fadeblack"
    # Dip to black is the longer sibling; flash/whip are the fast ones.
    assert (TRANSITIONS["dipblack"].default_duration
            > TRANSITIONS["fadeblack"].default_duration)
    assert TRANSITIONS["flash"].default_duration <= 0.3
    assert TRANSITIONS["whip"].default_duration <= 0.3


@pytest.mark.parametrize("raw,canonical", [
    ("crossfade", "dissolve"),
    ("cross-fade", "dissolve"),
    ("fade", "dissolve"),
    ("FADE", "dissolve"),
    ("punch", "zoomin"),
    ("punch-in", "zoomin"),
    ("whip-pan", "whip"),
    ("dip-to-black", "dipblack"),
    ("impact", "flash"),
    ("fadewhite", "flash"),
    ("slide-left", "slideleft"),
    ("wipe_up", "wipeup"),
    ("cut", "cut"),
    ("hard cut", "cut"),
    ("dissolve", "dissolve"),
    ("circleopen", "circleopen"),
    ("not-a-transition", "dissolve"),
    ("", "dissolve"),
    (None, "dissolve"),
])
def test_normalize_aliases(raw, canonical):
    assert normalize_transition(raw) == canonical


def test_grammar_reveal_keyword_punches_in():
    name, duration, _ = choose_transition(
        {"beat": "setup", "index": 0, "narration": "Then the secret is revealed."})
    assert name in ("flash", "zoomin")
    assert duration > 0
    name, _, _ = choose_transition(
        {"index": 2, "narration": "Suddenly, everything changed."})
    assert name in ("flash", "zoomin")


def test_grammar_reveal_beat():
    for index in range(4):
        name, _, _ = choose_transition({"beat": "reveal", "index": index})
        assert name in ("flash", "zoomin")


def test_grammar_scene_change_slides_or_wipes():
    for index in range(4):
        name, _, _ = choose_transition(
            {"beat": "scene_change", "index": index})
        assert name.startswith(("slide", "wipe"))


def test_grammar_meanwhile_slides_and_direction_varies_by_parity():
    even, _, _ = choose_transition(
        {"index": 0, "narration": "Meanwhile, back at the palace."})
    odd, _, _ = choose_transition(
        {"index": 1, "narration": "Meanwhile, elsewhere in the city."})
    assert even.startswith("slide") and odd.startswith("slide")
    assert even != odd


def test_grammar_cliffhanger_fades_to_black():
    name, duration, _ = choose_transition(
        {"beat": "cliffhanger", "index": 9, "total": 11})
    assert name in ("fadeblack", "dipblack")
    assert duration >= 0.6
    name, _, _ = choose_transition(
        {"index": 9, "total": 11, "narration": "The final door opens."})
    assert name in ("fadeblack", "dipblack")


def test_grammar_battle_whips_or_cuts():
    for index in range(4):
        name, _, _ = choose_transition(
            {"index": index, "narration": "The battle begins at dawn."})
        assert name in ("whip", "cut")


def test_grammar_same_scene_alternates_cut_and_short_dissolve():
    first, first_d, _ = choose_transition({"beat": "same_scene", "index": 0})
    second, second_d, _ = choose_transition({"beat": "same_scene", "index": 1})
    assert (first, first_d) == ("cut", 0.0)
    assert second == "dissolve" and 0 < second_d <= 0.3


def test_grammar_never_repeats_previous_non_cut():
    contexts = [
        {"beat": "reveal", "index": 0},
        {"beat": "scene_change", "index": 0},
        {"beat": "cliffhanger", "index": 3, "total": 5},
        {"beat": "setup", "index": 0},
        {"beat": "escalation", "index": 0},
        {"beat": "emotion", "index": 0},
        {"beat": "hook", "index": 0},
        {"index": 0, "narration": "Meanwhile, elsewhere."},
        {"index": 1, "narration": "Suddenly the secret is out."},
    ]
    for context in contexts:
        first, _, _ = choose_transition(context)
        again, _, _ = choose_transition({**context, "previous": first})
        if first != "cut":
            assert again != first, context


def test_grammar_previous_alias_counts_as_repeat():
    # "fade" is dissolve, so a setup dissolve must swap away from it.
    name, _, _ = choose_transition({"beat": "setup", "previous": "fade"})
    assert name != "dissolve"


def test_grammar_is_deterministic():
    context = {"beat": "escalation", "index": 3, "total": 10,
               "previous": "dissolve",
               "narration": "His power keeps growing."}
    results = {choose_transition(context) for _ in range(5)}
    assert len(results) == 1
    name, duration, reason = results.pop()
    assert name in TRANSITIONS and reason


def test_grammar_empty_context_still_chooses():
    name, duration, reason = choose_transition()
    assert name in TRANSITIONS and reason
    name, _, _ = choose_transition({})
    assert name in TRANSITIONS


def _offsets(graph):
    return [float(m) for m in re.findall(r"offset=([0-9.]+)", graph)]


def test_build_xfade_chain_offsets_and_total():
    graph, total, out = build_xfade_chain(
        [2.0, 3.0, 2.0],
        [{"style": "dissolve", "duration": 0.5},
         {"style": "slideleft", "duration": 0.4}])
    assert out == "vout"
    # First overlap starts at 2.0-0.5; running total then 4.5, so the
    # second starts at 4.5-0.4.  Total = 7 - 0.9.
    assert _offsets(graph) == [1.5, 4.1]
    assert total == pytest.approx(6.1)
    assert "xfade=transition=fade:" in graph
    assert "xfade=transition=slideleft:" in graph
    for i in range(3):
        assert f"[{i}:v]fps=30,format=yuv420p,setsar=1,settb=AVTB,setpts=PTS-STARTPTS[v{i}]" in graph
    assert graph.endswith("[vout]")


def test_build_xfade_chain_cut_uses_concat():
    graph, total, _ = build_xfade_chain(
        [2.0, 2.0, 2.0],
        [{"style": "cut", "duration": 0.0},
         {"style": "flash", "duration": 0.25}])
    assert "concat=n=2:v=1:a=0" in graph
    assert "xfade=transition=fadewhite:duration=0.250:offset=3.750" in graph
    assert total == pytest.approx(5.75)


def test_build_xfade_chain_clamps_to_45_percent():
    resolved = resolve_transitions(
        [1.0, 4.0], [{"style": "dissolve", "duration": 3.0}])
    assert resolved[0]["duration"] == pytest.approx(0.45)
    graph, total, _ = build_xfade_chain(
        [1.0, 4.0], [{"style": "dissolve", "duration": 3.0}])
    assert "duration=0.450" in graph
    assert total == pytest.approx(4.55)


def test_build_xfade_chain_defaults_and_aliases():
    # Bare names / aliases take registry default durations.
    graph, total, _ = build_xfade_chain([2.0, 2.0], ["crossfade"])
    assert "xfade=transition=fade:duration=0.400" in graph
    assert total == pytest.approx(3.6)
    graph, _, _ = build_xfade_chain([2.0, 2.0], [("whip-pan", 0.2)])
    assert "xfade=transition=smoothleft:duration=0.200" in graph
    graph, total, _ = build_xfade_chain([2.0, 2.0], [None])
    assert "concat=n=2" in graph and total == pytest.approx(4.0)


def test_build_xfade_chain_single_clip():
    graph, total, out = build_xfade_chain([2.5], [])
    assert total == 2.5 and out == "vout"
    assert graph == "[0:v]fps=30,format=yuv420p,setsar=1,settb=AVTB,setpts=PTS-STARTPTS[vout]"


def test_build_xfade_chain_rejects_wrong_boundary_count():
    with pytest.raises(ValueError):
        build_xfade_chain([2.0, 2.0, 2.0], [{"style": "cut"}])
    with pytest.raises(ValueError):
        build_xfade_chain([], [])


def test_build_acrossfade_chain_matches_video_total():
    durations = [2.0, 3.0, 2.0]
    transitions = [{"style": "dissolve", "duration": 0.5},
                   {"style": "cut", "duration": 0.0}]
    _vgraph, vtotal, _ = build_xfade_chain(durations, transitions)
    agraph, atotal, aout = build_acrossfade_chain(durations, transitions)
    assert aout == "aout"
    assert atotal == pytest.approx(vtotal)
    assert "acrossfade=d=0.500" in agraph
    assert "concat=n=2:v=0:a=1" in agraph
    for i in range(3):
        assert f"[{i}:a]aresample=48000" in agraph


def test_editor_transition_plan_normalizes_styles():
    from core.editor.model import TimelineClip
    from core.editor.render import _transition_plan

    first = TimelineClip("a.mp4", start=0, duration=2)
    # Legacy default stays "fade" with the requested duration.
    second = TimelineClip("b.mp4", start=2, duration=2)
    plan = _transition_plan([first, second], 0.5)
    assert plan[0] == {"duration": 0.5, "style": "fade"}
    # Canonical names and aliases resolve; cut forces zero duration.
    whip = TimelineClip("b.mp4", start=2, duration=2,
                        transition=0.3, transition_style="whip-pan")
    assert _transition_plan([first, whip], 0.5)[0]["style"] == "whip"
    cut = TimelineClip("b.mp4", start=2, duration=2,
                       transition=0.8, transition_style="cut")
    assert _transition_plan([first, cut], 0.5)[0] == {
        "duration": 0.0, "style": "cut"}
    unknown = TimelineClip("b.mp4", start=2, duration=2,
                           transition=0.8, transition_style="bogus")
    assert _transition_plan([first, unknown], 0.5)[0]["style"] == "dissolve"
