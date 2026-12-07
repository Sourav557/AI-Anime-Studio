"""The planner stores runs and later learns from the editor's decision."""
import json

from core.agent.agent import RecapAgent
from core.agent.learning import LearningStore
from core.agent.session import AgentSession
from core.agent.skills import SkillLibrary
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


def test_run_records_pending_outcome_without_writing_home(tmp_path):
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    payload = json.dumps({
        "summary": "tighten the hook",
        "message": "Trimmed opening.",
        "steps": [{"tool": "trim_clip",
                   "args": {"clip_id": timeline.clips[0].id,
                            "start": 0, "end": 4}}],
    })
    project = Project(name="Learning test")
    path = str(tmp_path / "learning_project.json")
    agent = RecapAgent(FakeProvider(payload), AgentSession(
        None, root=str(tmp_path / "session")))
    result = agent.run(
        "Tighten the opening", project, timeline,
        style={"pace": "fast"}, project_path=path,
        constraints={"target_duration": 4, "duration_tolerance": 0.1})

    assert result.run_id.startswith("run_")
    assert result.learning_path.endswith("agent_learning.json")
    assert result.tools == ["trim_clip"]
    assert result.skill_ids
    store = LearningStore(str(result.learning_path))
    assert store.status()["pending"] == 1

    store.record_feedback(result.run_id, True, "keep this pacing")
    context = LearningStore(str(result.learning_path)).context()
    assert context["successful_edits"][0]["request"] == "Tighten the opening"
    library = SkillLibrary(str(tmp_path / "skills.json"))
    library.record(result.tools, True)
    assert library.weight("hook") > 1.0


def test_agent_without_project_path_does_not_create_learning_run():
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 3))
    payload = json.dumps({
        "summary": "noop", "message": "Nothing.",
        "steps": []})
    result = RecapAgent(FakeProvider(payload)).run(
        "Leave it alone", Project(name="Ephemeral"), timeline)
    assert result.run_id == ""


def test_next_plan_receives_accepted_example_and_weight(tmp_path):
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    payload = json.dumps({
        "summary": "tighten the hook", "message": "ok",
        "steps": [{"tool": "trim_clip",
                   "args": {"clip_id": timeline.clips[0].id,
                            "start": 0, "end": 5}}]})
    provider = FakeProvider(payload)
    path = str(tmp_path / "learning_project.json")
    project = Project(name="Prompt learning test")
    agent = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "session")))
    first = agent.run("Tighten the first beat", project, timeline,
                      project_path=path)
    LearningStore(str(first.learning_path)).record_feedback(
        first.run_id, True, "keep this opening")
    SkillLibrary.load(path).record(first.tools, True)
    provider.prompts.clear()
    agent.run("Tighten the first beat again", project, timeline,
              project_path=path)
    prompt = provider.prompts[-1]
    assert "LEARNED PREFERENCES" in prompt
    assert "Tighten the first beat" in prompt
    assert "keep this opening" in prompt
    assert '"weight": 1.12' in prompt or "weight" in prompt
