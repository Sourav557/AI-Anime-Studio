"""v7 event graph + multi-shot beat tests."""
from core.explainer.events import (beat_line, build_events,
                                   central_question,
                                   group_multi_shot_beats,
                                   temporal_edges)
from core.explainer.render import build_ass


def _cand(i, start, label, action="falling", conf=0.9):
    return {
        "shot": {"id": f"shot_{i:04d}", "start": start,
                 "end": start + 4.0, "slice_in": start,
                 "slice_out": start + 2.6, "importance": 0.6,
                 "motion": 0.3, "brightness": 0.5,
                 "crop_center_x": 0.5},
        "consensus": {"confidence": conf, "facts": {
            "people": "1", "subject": "man", "action": action,
            "setting": "sky", "object": "unknown"}},
        "clip_pass": True, "clip_labels": [label], "window": i // 4,
    }


def _pool():
    labels = ["falling through sky", "face close-up",
              "glowing circular device", "crowd watching",
              "bridge at sunset", "old woman"]
    return [_cand(i, i * 6.0, labels[i % len(labels)])
            for i in range(24)]


def test_events_traceable_with_dialogue():
    events = build_events(
        _pool()[:2],
        dialogue=[{"start": 1.0, "end": 3.0, "text": "Who are you?"}])
    assert events[0]["id"] == "ev_shot_0000"
    assert events[0]["dialogue"] == "Who are you?"
    assert events[0]["verified"] is True
    assert events[0]["evidence_frames"]
    edges = temporal_edges(events)
    assert any(e["relation"] == "before" for e in edges)


def test_central_question_synopsis_prior():
    events = build_events(_pool())
    q = central_question(events, synopsis="A hero faces a glowing "
                                          "device. He must choose.")
    assert q.endswith("?")
    assert "glowing" in q
    q2 = central_question(events)
    assert q2.endswith("?")


def test_multi_shot_beats_shape_and_citations():
    events = build_events(_pool())
    beats, info = group_multi_shot_beats(
        events, target_seconds=55, source_duration=144.0)
    assert len(beats) == 6
    assert [b["role"] for b in beats] == [
        "hook", "promise", "escalation", "reversal", "climax",
        "cliffhanger"]
    assert info["shots_used"] >= 12
    for beat in beats:
        assert 1 <= len(beat["events"]) <= 4
        assert beat["event_ids"] == [e["id"] for e in beat["events"]]
        assert beat["line"]
    words = sum(len(b["line"].split()) for b in beats)
    assert 90 <= words <= 180
    assert "?" in beats[0]["line"]
    assert "?" in beats[-1]["line"]


def test_beat_line_no_risky_specifics():
    events = build_events(_pool())
    beats, _ = group_multi_shot_beats(events, source_duration=144.0)
    for beat in beats:
        for word in ("shield", "bouquet", "sword", "castle"):
            assert word not in beat["line"].lower()


def test_captions_beat_duration_multi_shot():
    segments = [
        {"duration": 2.5, "transition_seconds": 0.35,
         "narration": "The hero falls through the sky tonight.",
         "narration_seconds": 7.0, "beat_duration": 7.5},
        {"duration": 2.5, "transition_seconds": 0.08,
         "narration": ""},
        {"duration": 2.5, "transition_seconds": 0.35,
         "narration": ""},
    ]
    ass = build_ass(segments, 1280, 720, title="")
    assert "falls" in ass
    assert ass.count("Dialogue: 0") >= 2
