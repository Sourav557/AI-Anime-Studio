"""Tests for the agent benchmark harness structure."""
from tools.agent_benchmark import build_timeline, plans_for


def test_benchmark_plans_reference_each_timeline_ids():
    timeline = build_timeline("samples/test.mp4")
    plans = plans_for(timeline)
    ids = {clip.id for clip in timeline.clips}
    assert [plan["name"] for plan in plans] == [
        "tighten", "captions", "title"]
    tighten = plans[0]["plan"]["steps"]
    assert tighten[0]["tool"] == "delete_clip"
    assert tighten[0]["args"]["clip_id"] in ids
    assert tighten[-1]["args"]["clip_id"] in ids
