"""Native offline director: deterministic, keyless, safe."""
import json

from core.agent.agent import RecapAgent
from core.agent.session import AgentSession
from core.ai.native_provider import NativeEditorProvider
from core.ai.script import get_provider
from core.editor.model import Timeline
from core.project import load_project


def _context():
    return {
        "project": {"name": "Native test"},
        "style": {"pace": "fast"},
        "skills": {"top": [{"id": "hook", "weight": 1.4}]},
        "learning": {"cautions": []},
        "clips": [
            {"clip_id": 1, "track": 0, "role": "video", "start": 0,
             "duration": 8, "text": "", "audio_bus": ""},
            {"clip_id": 2, "track": 0, "role": "video", "start": 8,
             "duration": 6, "text": "", "audio_bus": ""},
        ],
        "segments": [
            {"start": 1.0, "end": 4.0, "narration": "A hero enters."},
        ],
    }


def test_native_provider_is_selectable():
    provider = get_provider("native")
    assert isinstance(provider, NativeEditorProvider)


def test_native_director_is_deterministic_and_valid():
    provider = NativeEditorProvider()
    first = provider.plan_edit("tighten the opening and add captions", _context())
    second = NativeEditorProvider().plan_edit(
        "tighten the opening and add captions", _context())
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["steps"]
    assert any(step["tool"] == "trim_clip" for step in first["steps"])
    assert any(step["tool"] == "add_caption" for step in first["steps"])


def test_native_director_bounds_creative_request():
    plan = NativeEditorProvider().plan_edit(
        "add wipes to every shot", _context())
    transitions = [step for step in plan["steps"]
                   if step["tool"] == "set_transition"]
    assert 1 <= len(transitions) <= 4
    assert all(step["args"]["duration"] <= 0.35 for step in transitions)
    assert "wipe" in plan["summary"].lower() or "transition" in plan["summary"].lower()


def test_native_agent_runs_offline(tmp_path):
    project = load_project("acceptance/pilot_3min.json")
    timeline = Timeline.from_project(project)
    agent = RecapAgent(NativeEditorProvider(), AgentSession(
        None, root=str(tmp_path / "native_session")))
    result = agent.run(
        "tighten the opening and add captions", project, timeline,
        project_path=str(tmp_path / "native.json"))
    assert result.tools
    assert result.changes
    assert not any(issue.get("severity") == "error" for issue in result.issues)
    # The run is recorded because project_path was supplied.
    assert result.run_id
    assert result.learning_path


def test_native_director_respects_step_cap():
    provider = NativeEditorProvider()
    context = {
        "project": {"name": "Cap"},
        "style": {"pace": "fast"},
        "skills": {"top": []},
        "learning": {},
        "segments": [],
        "clips": [
            {"clip_id": index, "track": 0, "role": "video",
             "start": float(index * 10), "duration": 10.0}
            for index in range(1, 60)
        ],
    }
    plan = provider.plan_edit("make the recap under 90 seconds", context)
    assert len(plan["steps"]) <= 40


def test_native_can_delete_low_story_beats_for_target():
    clips = [{"clip_id": index, "track": 0, "role": "video",
              "start": float(index * 10), "duration": 10.0,
              "segment_id": index} for index in range(1, 21)]
    context = {
        "project": {"name": "target"}, "style": {"pace": "fast"},
        "skills": {"top": []}, "learning": {}, "segments": [],
        "clips": clips,
        "story_graph": {
            "beats": [{"segment_id": index, "importance": 0.1}
                      for index in range(1, 21)],
            "protected_ids": [1],
        },
    }
    plan = NativeEditorProvider().plan_edit(
        "make the recap under 60 seconds", context)
    assert plan["steps"]
    assert any(step["tool"] == "delete_beat" for step in plan["steps"])
    assert len(plan["steps"]) <= 40
