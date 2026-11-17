"""Tests for source-audio beats, hook ranking and series memory."""
import numpy as np
import pytest

from core.agent.beats import estimate_bpm
from core.agent.coverage import build_blueprint, rank_hook
from core.agent.memory import SeriesMemory


def test_estimate_bpm_from_120_click_track():
    rate = 22050
    duration = 10
    samples = np.zeros(rate * duration, dtype=np.float32)
    for beat in range(duration * 2 - 1):
        samples[int(beat * rate / 2)] = 0.9
    result = estimate_bpm(samples, rate)
    assert result["bpm"] == pytest.approx(120, abs=2)
    assert result["beat_times"]


def test_rank_hook_prefers_stakes_over_first_beat():
    beats = [
        {"beat_id": "b1", "text": "They walk into school."},
        {"beat_id": "b2", "text": "He reveals the secret!"},
        {"beat_id": "b3", "text": "A quiet conversation."},
    ]
    hook, reason = rank_hook(beats)
    assert hook["beat_id"] == "b2"
    assert "secret" in reason


def test_blueprint_records_hook_reason():
    coverage = {"beats": [
        {"beat_id": "b1", "start": 0, "end": 4, "text": "Setup"},
        {"beat_id": "b2", "start": 4, "end": 8, "text": "A trap!"},
        {"beat_id": "b3", "start": 8, "end": 12, "text": "Middle"},
        {"beat_id": "b4", "start": 12, "end": 16, "text": "Climax"},
        {"beat_id": "b5", "start": 16, "end": 20, "text": "End"},
    ]}
    blueprint = build_blueprint(coverage, {"pacing": "fast"}, 60)
    assert blueprint["hook"]["beat_id"] == "b2"
    assert blueprint["hook"]["reason"]


def test_series_memory_roundtrip_and_blocked_terms(tmp_path):
    path = tmp_path / "episode.json"
    memory = SeriesMemory.load(str(path), None)
    memory.data["series"] = "Test Series"
    memory.data["spoiler_terms"] = ["episode 2 twist"]
    memory.record_episode("episode 1", "The hero arrives.",
                          spoilers=["the brother is alive"])
    loaded = SeriesMemory.load(str(path), None)
    assert loaded.data["series"] == "Test Series"
    assert "episode 2 twist" in loaded.blocked_terms()
    assert "the brother is alive" in loaded.blocked_terms()
    assert loaded.data["episodes"][0]["name"] == "episode 1"

