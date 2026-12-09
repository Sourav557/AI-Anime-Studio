"""Tests for professional acceptance, transcript cuts, audio and candidates."""
from types import SimpleNamespace

from core.agent.active_speaker import reframe_keyframes, track_subject
from core.agent.candidates import choose_candidate
from core.agent.professional import (
    acceptance, delivery_gate, technical_report,
)
from core.agent.transcript_edit import (
    Word, cut_plan, kept_duration, text_after_cuts, words_from_dialogues,
)
from core.audio.finish import (
    audio_report, close_dialogue_gaps, dialogue_gaps, mastering_chain,
)
from core.editor.model import Timeline, TimelineClip


def _timeline():
    timeline = Timeline()
    for index in range(3):
        timeline.add(TimelineClip(
            "a.png", float(index * 2), 2, track=0, role="video",
            media_type="image"))
        timeline.add(TimelineClip(
            "a.wav", float(index * 2) + 0.1, 2.0, track=2,
            role="audio", media_type="audio", audio_bus="dialogue"))
    timeline.add(TimelineClip(
        "c", 0.2, 5, track=3, role="caption", media_type="caption",
        text="Caption", name="Caption"))
    return timeline


def test_transcript_cut_plan_removes_fillers_and_pauses():
    words = words_from_dialogues([
        {"start": 0.0, "end": 0.2, "text": "Um"},
        {"start": 0.25, "end": 0.5, "text": "hello"},
        {"start": 1.2, "end": 1.4, "text": "there"},
        {"start": 1.5, "end": 1.7, "text": "there"},
    ])
    cuts = cut_plan(words, min_pause=0.4)
    assert cuts
    assert "Um" not in text_after_cuts(words, cuts)
    assert kept_duration(words, cuts) < words[-1].end - words[0].start


def test_audio_gap_report_and_close():
    timeline = _timeline()
    assert dialogue_gaps(timeline) == []
    gaps = Timeline()
    gaps.add(TimelineClip("a.wav", 0.0, 1.0, track=2, role="audio",
                          audio_bus="dialogue"))
    gaps.add(TimelineClip("b.wav", 1.4, 1.0, track=2, role="audio",
                          audio_bus="dialogue"))
    assert len(dialogue_gaps(gaps)) == 1
    close_dialogue_gaps(gaps)
    assert audio_report(gaps).gaps == 0
    assert "loudnorm" in mastering_chain()


def test_technical_report_and_delivery_gate():
    timeline = _timeline()
    report = technical_report(timeline)
    assert report.video_clips == 3
    assert report.dialogue_gap_seconds == 0
    assert acceptance(report)["passed"]
    gate = delivery_gate(report, agent_confidence=0.9,
                         settings={"allow_l4_delivery": False})
    assert gate.allowed is False
    assert "disabled" in " ".join(gate.reasons)


def test_active_speaker_keyframes():
    scale, position = reframe_keyframes([(0.4, 0.5), (0.6, 0.5)], 4.0)
    assert len(scale) == 2
    assert scale[-1]["time"] == 4.0
    assert position[0]["x"] > position[1]["x"]


def test_candidate_selection_prefers_valid_plan():
    timeline = _timeline()

    clip_id = timeline.clips[0].id

    class Provider:
        def plan_edit(self, prompt, context):
            if "hook" in prompt:
                return {"summary": "hook", "steps": [
                    {"tool": "trim_clip",
                     "args": {"clip_id": clip_id, "end": 1.0}}]}
            return {"summary": "other", "steps": []}

    winner, rows = choose_candidate(Provider(), "edit",
                                    {"clips": []}, timeline)
    assert winner.label == "hook"
    assert len(rows) == 4
