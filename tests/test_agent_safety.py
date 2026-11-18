"""Tests for overlay safety, hook ranking and rhythm verification."""
from core.agent.constraints import ConstraintLedger
from core.agent.coverage import rank_hook
from core.agent.safety import assess_overlays
from core.editor.model import Timeline, TimelineClip


def test_center_title_is_flagged():
    timeline = Timeline()
    timeline.add(TimelineClip(
        "", 0, 2, track=3, role="caption", media_type="caption",
        text="EPISODE 1", effects={"title_style": {
            "font_size": 72, "position": "center", "color": "#FFFFFF"}}))
    result = assess_overlays(timeline, 1080, 1920)
    codes = {issue["code"] for issue in result["issues"]}
    assert "center_title_risk" in codes


def test_caption_overlap_is_flagged():
    timeline = Timeline()
    for start in (0, 1):
        timeline.add(TimelineClip(
            "", start, 2, track=3, role="caption",
            media_type="caption", text="Line"))
    result = assess_overlays(timeline, 1080, 1920)
    assert any(issue["code"] == "caption_collision"
               for issue in result["issues"])


def test_intro_beats_are_excluded_from_hook_ranking():
    beats = [
        {"beat_id": "b1", "kind": "intro", "text": "Channel intro logo!"},
        {"beat_id": "b2", "kind": "scene", "text": "He reveals the secret!"},
    ]
    hook, reason = rank_hook(beats)
    assert hook["beat_id"] == "b2"
    assert "secret" in reason


def test_rhythm_variation_verifier():
    timeline = Timeline()
    for start in (0, 2, 4, 6):
        timeline.add(TimelineClip("samples/test.mp4", start, 2))
    ledger = ConstraintLedger.from_dict(
        {"require_rhythm_variation": True, "min_cut_variation": 0.15})
    codes = {issue["code"] for issue in ledger.verify(timeline)}
    assert "fixed_rhythm" in codes

