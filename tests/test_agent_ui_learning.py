"""The Agent dialog's Apply/Discard bridge must reach the learning store."""
from types import SimpleNamespace

from core.agent.learning import LearningStore
from core.agent.skills import SkillLibrary
from ui.components.timeline_editor import AgentDialog


def _stub(project_path, run_id, tools):
    stub = SimpleNamespace()
    stub._result = SimpleNamespace(run_id=run_id, tools=tools)
    stub.view = SimpleNamespace(project_path=project_path)
    stub.messages = []
    stub._append = stub.messages.append
    return stub


def test_apply_bridge_records_accept_and_credits_skills(tmp_path):
    project = str(tmp_path / "ep1.json")
    store = LearningStore.load(project)
    run_id = store.begin_run("tighten", "plan", tools=["trim_clip"])
    stub = _stub(project, run_id, ["trim_clip"])
    AgentDialog._record_feedback(stub, True)
    assert LearningStore.load(project).status()["accepted"] == 1
    assert SkillLibrary.load(project).weight("hook") > 1.0
    assert any("Learning saved" in message for message in stub.messages)


def test_discard_bridge_records_reject_and_penalizes_skills(tmp_path):
    project = str(tmp_path / "ep1.json")
    store = LearningStore.load(project)
    run_id = store.begin_run("wipe", "plan", tools=["set_transition"])
    stub = _stub(project, run_id, ["set_transition"])
    AgentDialog._record_feedback(stub, False)
    assert LearningStore.load(project).status()["rejected"] == 1
    assert SkillLibrary.load(project).weight("transitions") < 1.0
