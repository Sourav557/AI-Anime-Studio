"""Quality Engine v4: rubric gates, repair planning, grammar, story map."""
from core.explainer.quality import (PUBLISHABLE_THRESHOLD, plan_repairs,
                                    score_plan)
from core.explainer.script import (apply_pronunciation, fix_grammar,
                                    grammar_issues, hookify)
from core.explainer.understand import story_map
from tests.test_explainer import _fake_analysis, _shot


def _seg(i, role, start, dur=5.0, speed=1.0, **kw):
    seg = {"beat": i, "role": role, "shot_id": f"shot_{i:04d}",
           "in": start, "out": start + dur * speed, "speed": speed,
           "duration": dur, "timeline_start": i * dur,
           "shot_start": start, "shot_end": start + dur * speed,
           "transition": "dissolve" if i % 2 else "cut",
           "crop_center_x": 0.5, "motion": 0.2, "importance": 0.6,
           "brightness": 0.5, "narration_seconds": dur - 0.3}
    seg.update(kw)
    return seg


def _line(text, evidence, seconds=4.7):
    return {"text": text, "evidence": evidence,
            "words": len(text.split()), "narration_seconds": seconds}


GOOD_TECH = {"duration": 35.0, "width": 1280, "height": 720,
             "expected_duration": 35.0, "black": [], "freeze": [],
             "silence": [], "lufs": -16.1, "true_peak": -1.5}
GOOD_CAPS = [{"start": i * 5.0, "end": i * 5.0 + 2.0,
              "text": "caption phrase here", "alignment": 2}
             for i in range(7)]


def _good_plan():
    texts = [
        ("Why is the hero standing alone in this city at sunset, "
         "and what is about to change?",
         "On screen: WHO: Hero | ACTION: standing alone | "
         "SETTING: city at sunset"),
        ("But the crowd watches the hero in silence, waiting for "
         "his first move.",
         "On screen: WHO: crowd | ACTION: watches hero | "
         "SETTING: street"),
        ("Because of that, the hero looks down, then back up with "
         "determination.",
         "On screen: WHO: Hero | ACTION: looks down then up, "
         "determined"),
        ("Then the hero runs through the dark sky toward the "
         "glowing orb.",
         "On screen: WHO: Hero | ACTION: runs | SETTING: dark sky "
         "| OBJECTS: glowing orb"),
        ("But the group runs with the hero, and the pace keeps "
         "rising fast.",
         "On screen: WHO: group | ACTION: running with hero"),
        ("Then the hero reaches for the mysterious object as "
         "everyone watches.",
         "On screen: WHO: Hero | ACTION: reaching for mysterious "
         "object | WHO: everyone watches"),
        ("The hero touches the object at last. What happens next?",
         "On screen: WHO: Hero | ACTION: touches object"),
    ]
    roles = ["hook", "setup", "escalation", "escalation",
             "escalation", "climax", "cliffhanger"]
    segments = [_seg(i, role, i * 18.0) for i, role in enumerate(roles)]
    lines = [_line(t, e) for t, e in texts]
    return segments, lines


def test_publishable_gate_requires_score_and_no_critical():
    segments, lines = _good_plan()
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95, technical=GOOD_TECH,
                        caption_events=GOOD_CAPS)
    assert report.overall >= PUBLISHABLE_THRESHOLD, report.summary()
    assert report.publishable, report.summary()
    # One critical flaw (descriptive hook) blocks the claim even
    # though the rest of the plan is clean.
    lines[0] = _line("The hero remains stationary in a cityscape "
                     "with buildings and a river.",
                     lines[0]["evidence"])
    blocked = score_plan(segments, lines, source_duration=130,
                         climax_time=95, technical=GOOD_TECH,
                         caption_events=GOOD_CAPS)
    assert not blocked.publishable
    assert any(f.code == "descriptive_hook" for f in blocked.critical)


def test_rubric_catches_refined_v3_flaws():
    segments, lines = _good_plan()
    segments[3]["speed"] = 0.35                      # slow-mo crawl
    lines[3] = _line("The hero flying through the sky, in dark "
                     "sky, night, the mood determined.",
                     lines[3]["evidence"])
    lines[1] = _line("The crowd watches Hero, who stands in the "
                     "center.", lines[1]["evidence"])
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95, technical=GOOD_TECH,
                        caption_events=GOOD_CAPS)
    codes = {f.code for f in report.flaws}
    assert "slowmo" in codes
    assert "fragment_participle_subject" in codes
    assert not report.publishable
    actions = plan_repairs(report)
    assert actions and all(a["action"] for a in actions)


def test_ungrounded_and_unaudited_cannot_claim_publishable():
    segments, lines = _good_plan()
    lines[2]["evidence"] = "No dialogue; a quiet visual moment."
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95)
    assert not report.publishable
    assert any(f.code == "ungrounded" for f in report.critical)
    assert report.scores["technical"] <= 8.0


def test_grammar_fix_and_hookify_and_pronunciation():
    assert "fragment_participle_subject" in grammar_issues(
        "The hero flying through the sky.")
    assert fix_grammar(
        "The hero flying through the sky, in dark sky, night, "
        "the mood determined.") == \
        "The hero is flying through the sky, in the dark night sky."
    assert fix_grammar("Group of people running, in open area.") == \
        "A group of people is running, in open area."
    hook = hookify("The hero remains stationary throughout the "
                   "frames, in cityscape with buildings and a river, "
                   "sunset sky.")
    assert hook.startswith("Why is the hero standing alone")
    assert "?" in hook and "frames" not in hook
    assert apply_pronunciation("Khun warns Rak") == "Koon warns Rahk"


def test_story_map_finds_late_climax_and_ending():
    shots = [_shot(i, i * 10.0, i * 10.0 + 5.0,
                   motion=0.05, motion_peak=0.05, audio_energy=0.2)
             for i in range(14)]
    shots[11].update(motion=0.9, motion_peak=1.2, audio_energy=0.95,
                     dialogue_words=20)
    shots[13].update(importance=0.9)
    smap = story_map(_fake_analysis(shots, duration=140.0))
    assert 105 <= smap["climax_time"] <= 120
    assert smap["ending_time"] >= 112


def test_caption_and_technical_gates():
    segments, lines = _good_plan()
    bad_caps = [{"start": 0.0, "end": 0.19, "text": "x" * 40,
                 "alignment": 8}]
    bad_tech = dict(GOOD_TECH, black=[[0.0, 0.97]],
                    lufs=-11.0, true_peak=-0.2)
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95, technical=bad_tech,
                        caption_events=bad_caps)
    codes = {f.code for f in report.flaws}
    assert {"black_frames", "caption_too_brief",
            "caption_not_bottom", "loudness_off"} <= codes
    assert not report.publishable


def test_v4_gibberish_lines_and_duration_gate():
    from core.explainer.script import grammar_issues
    for bad in ("The hero (person in white robe) hands. "
                "What happens next?",
                "But then, as the hero slowly lowers her hand, a "
                "subtle change in her demeanor suggests.",
                "The hero armored figures the armored figure on "
                "the left is talking to the one.",
                "But then, the hero with finger pointing points."):
        assert grammar_issues(bad), bad
    segments, lines = _good_plan()
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95, technical=GOOD_TECH,
                        caption_events=GOOD_CAPS, target_seconds=90)
    assert any(f.code == "duration_far_from_target"
               for f in report.critical)
    assert not report.publishable


def test_vision_judge_mismatch_blocks_publishable(tmp_path):
    import cv2
    import numpy as np
    from core.explainer.quality import judge_beat_frames
    frames = []
    for i in range(2):
        path = tmp_path / f"beat{i}.jpg"
        cv2.imwrite(str(path), np.full((90, 160, 3), 120, np.uint8))
        frames.append({"beat": i, "frames": [
            {"label": "mid", "path": str(path)}]})

    class FakeJudge:
        def generate_with_images(self, prompt, images):
            return ("1: VERDICT: MATCH | VISIBLE: hero in a city\n"
                    "2: VERDICT: MISMATCH | VISIBLE: empty landscape, "
                    "no crowd")
    judgements = judge_beat_frames(
        FakeJudge(), frames, [{}, {}],
        [{"text": "hero in city"}, {"text": "crowd watches"}],
        cache_path=str(tmp_path / "judge.json"))
    assert [j["verdict"] for j in judgements] == ["MATCH", "MISMATCH"]
    segments, lines = _good_plan()
    report = score_plan(segments, lines, source_duration=130,
                        climax_time=95, technical=GOOD_TECH,
                        caption_events=GOOD_CAPS,
                        vision_judgements=judgements)
    assert not report.publishable
    assert any(f.code == "vision_judge_mismatch"
               for f in report.critical)
