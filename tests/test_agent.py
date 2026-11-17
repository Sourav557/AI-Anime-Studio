"""Tests for the recap-editing agent core."""
import json

from core.agent.agent import RecapAgent
from core.agent.constraints import ConstraintLedger
from core.agent.planner import PlanError, parse_plan
from core.agent.session import AgentSession
from core.agent.tools import apply_patch, tool_catalog
from core.editor.model import Timeline, TimelineClip
from core.project import Project


class FakeProvider:
    def __init__(self, payload):
        self.payload = payload
        self.prompts = []

    def generate_text(self, prompt, system_prompt=None):
        self.prompts.append(prompt)
        return self.payload

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return self.payload


def _timeline():
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    timeline.add(TimelineClip("", 0, 2, track=3, role="caption",
                              media_type="caption", text="Line"))
    return timeline


def test_apply_patch_trim_split_caption_title():
    timeline = _timeline()
    result = apply_patch(timeline, [
        {"tool": "trim_clip", "args": {"clip_id": timeline.clips[0].id, "start": 1, "end": 5}},
        {"tool": "add_caption", "args": {"text": "Hook", "start": 0,
                                         "duration": 1.5}},
        {"tool": "add_title", "args": {"text": "Episode 1", "start": 0,
                                       "duration": 2,
                                       "preset": "big_center"}},
    ])
    assert result.ok, result.errors
    assert len(result.changes) == 3
    assert len(result.timeline.clips) == 4
    assert result.timeline.clips[0].start == 1
    assert any(c.text == "Episode 1" for c in result.timeline.clips)


def test_apply_patch_rejects_unknown_clip():
    timeline = _timeline()
    result = apply_patch(timeline, [
        {"tool": "trim_clip", "args": {"clip_id": 999999, "end": 3}},
    ])
    assert not result.ok
    assert "does not exist" in result.errors[0]


def test_constraints_detect_duration_and_short_shots():
    timeline = _timeline()
    ledger = ConstraintLedger.from_dict({
        "target_duration": 30, "duration_tolerance": 1,
        "min_shot_duration": 10.0,
    })
    codes = {issue["code"] for issue in ledger.verify(timeline)}
    assert "duration" in codes
    assert "min_shot" in codes


def test_parse_plan_accepts_fenced_json():
    plan = parse_plan("```json\n" + json.dumps({
        "summary": "trim", "message": "ok",
        "steps": [{"tool": "trim_clip",
                   "args": {"clip_id": 1, "end": 4}}],
    }) + "\n```")
    assert plan["summary"] == "trim"
    assert plan["steps"][0]["tool"] == "trim_clip"


def test_parse_plan_rejects_unknown_tool():
    try:
        parse_plan('{"summary":"x","steps":[{"tool":"rm_rf","args":{}}]}')
    except PlanError as exc:
        assert "unknown tool" in str(exc)
    else:
        raise AssertionError("expected PlanError")


def test_agent_run_returns_patch_and_artifacts(tmp_path):
    timeline = _timeline()
    payload = json.dumps({
        "summary": "trim the clip",
        "message": "Trimmed 1-5s.",
        "steps": [{"tool": "trim_clip",
                   "args": {"clip_id": timeline.clips[0].id,
                            "start": 0, "end": 4}}],
    })
    provider = FakeProvider(payload)
    project = Project(name="Agent test")
    agent = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "agent_session")))
    result = agent.run("Trim to 1-5 seconds", project, timeline,
                       constraints={"target_duration": 4,
                                    "duration_tolerance": 0.1})
    assert result.summary == "trim the clip"
    assert result.changes
    assert result.issues == []
    assert result.session_dir
    assert result.coverage["beats"]
    assert result.blueprint["sections"]
    assert result.rhythm["cut_policy"]
    assert "trim_clip" in tool_catalog()


def test_agent_reports_bad_plan_without_editing():
    provider = FakeProvider("not json")
    project = Project(name="Agent test")
    result = RecapAgent(provider).run("do it", project, _timeline())
    assert result.issues
    assert result.issues[0]["code"] == "plan"
    assert result.timeline.duration == 6


