"""Brutal conditions for the editing agent's learning loop."""
import json
import os
import random
import threading

import pytest

from core.agent.agent import RecapAgent
from core.agent.learning import LearningStore
from core.agent.session import AgentSession
from core.agent.skills import (
    MAX_WEIGHT, MIN_WEIGHT, SkillLibrary,
)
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
    return timeline


def test_corrupt_learning_file_recovers(tmp_path):
    path = tmp_path / "learning.json"
    path.write_text("{not valid json", encoding="utf-8")
    store = LearningStore(str(path))
    run_id = store.begin_run("recover", "plan", tools=["trim_clip"])
    store.record_feedback(run_id, True)
    reloaded = LearningStore(str(path))
    assert reloaded.status()["accepted"] == 1
    assert reloaded.runs[0]["request"] == "recover"


def test_relative_learning_path_writes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store = LearningStore("relative_learning.json")
    run_id = store.begin_run("relative", "plan")
    store.record_feedback(run_id, True)
    assert os.path.isfile(tmp_path / "relative_learning.json")
    assert LearningStore("relative_learning.json").status()["accepted"] == 1


def test_two_stores_do_not_lose_runs(tmp_path):
    path = str(tmp_path / "learning.json")
    first = LearningStore(path)
    second = LearningStore(path)
    run_a = first.begin_run("a", "plan a")
    run_b = second.begin_run("b", "plan b")
    first.record_feedback(run_a, True)
    second.record_feedback(run_b, False)
    reloaded = LearningStore(path)
    ids = {run["run_id"] for run in reloaded.runs}
    assert ids == {run_a, run_b}
    assert reloaded.status()["accepted"] == 1
    assert reloaded.status()["rejected"] == 1


def test_feedback_from_stale_store_is_preserved(tmp_path):
    path = str(tmp_path / "learning.json")
    writer = LearningStore(path)
    run_id = writer.begin_run("stale", "plan")
    stale = LearningStore(path)
    writer.record_feedback(run_id, True, "kept")
    stale.begin_run("other", "plan")
    reloaded = LearningStore(path)
    assert any(run["run_id"] == run_id and run["accepted"] is True
               for run in reloaded.runs)


def test_malformed_runs_do_not_break_context(tmp_path):
    path = tmp_path / "learning.json"
    path.write_text(json.dumps({
        "version": 1,
        "runs": [
            None,
            {},
            {"run_id": "bad", "accepted": True, "style": "not-a-dict",
             "tools": "trim_clip", "changes": "nope"},
             {"run_id": "good", "accepted": True, "request": "ok",
              "tools": ["trim_clip"], "style": {"pace": "fast"}},
        ],
    }), encoding="utf-8")
    context = LearningStore(str(path)).context()
    assert context["decisions"] == 2
    assert context["successful_edits"][-1]["request"] == "ok"
    json.dumps(context)


def test_run_cap_keeps_store_bounded(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    for index in range(510):
        store.begin_run(f"run {index}", "plan")
    assert len(store.runs) == 500
    assert store.runs[-1]["request"] == "run 509"


def test_weights_saturate_and_counts_persist(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    for _ in range(40):
        library.record(["trim_clip"], True)
    assert library.weight("hook") == MAX_WEIGHT
    for _ in range(40):
        library.record(["set_transition"], False)
    assert library.weight("transitions") == MIN_WEIGHT
    reloaded = SkillLibrary(str(tmp_path / "skills.json"))
    assert reloaded.weight("hook") == MAX_WEIGHT
    assert reloaded.weight("transitions") == MIN_WEIGHT


def test_skill_credit_is_tool_scoped(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    touched = library.record(["add_caption"], True)
    assert "captions" in touched
    assert "accessibility" in touched
    assert "hook" not in touched
    assert library.weight("hook") == 1.0


def test_concurrent_skill_libraries_merge_stats(tmp_path):
    path = str(tmp_path / "skills.json")
    first = SkillLibrary(path)
    second = SkillLibrary(path)
    first.record(["trim_clip"], True)
    second.record(["set_transition"], False)
    merged = SkillLibrary(path)
    assert merged.weight("hook") > 1.0
    assert merged.weight("transitions") < 1.0


def test_custom_skill_rejects_unknown_tools(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    with pytest.raises(ValueError, match="Unknown timeline"):
        library.add_custom("bad", "do something", ["rm_rf"])
    with pytest.raises(ValueError, match="at least one"):
        library.add_custom("empty", "do something", [])


def test_skill_ids_are_case_insensitive(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    assert library.weight("HOOK") == 1.0
    assert library.set_weight("Hook", 1.3) == 1.3
    assert library.weight("hook") == 1.3


def test_rejected_patterns_reach_next_agent_prompt(tmp_path):
    path = str(tmp_path / "project.json")
    timeline = _timeline()
    payload = json.dumps({
        "summary": "add transition", "message": "ok",
        "steps": [{"tool": "set_transition",
                   "args": {"clip_id": timeline.clips[0].id,
                            "duration": 0.4}}]})
    provider = FakeProvider(payload)
    project = Project(name="Reject test")
    agent = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "sessions")))
    first = agent.run("Wipe it", project, timeline, project_path=path)
    store = LearningStore(first.learning_path)
    store.record_feedback(first.run_id, False, "too many wipes")
    SkillLibrary.load(path).record(first.tools, False)
    provider.prompts.clear()
    agent.run("Wipe it again", project, timeline, project_path=path)
    prompt = provider.prompts[-1]
    assert "too many wipes" in prompt
    assert "avoid_edits" in prompt


def test_randomized_learning_persistence(tmp_path):
    rng = random.Random(4242)
    tools = ["trim_clip", "add_caption", "set_transition", "set_volume",
             "insert_broll", "set_keyframes"]
    path = str(tmp_path / "learning.json")
    store = LearningStore(path)
    accepted = rejected = 0
    for index in range(120):
        run_id = store.begin_run(
            f"request {index}", f"plan {index}",
            style={"pace": rng.choice(["fast", "slow"]),
                   "grade": rng.choice(["warm", "cold"])},
            tools=rng.sample(tools, rng.randint(1, 3)),
            critic={"weighted": rng.uniform(0, 10)})
        decision = rng.random() > 0.4
        store.record_feedback(run_id, decision, f"note {index}")
        accepted += int(decision)
        rejected += int(not decision)
    final = LearningStore(path)
    assert final.status()["accepted"] == accepted
    assert final.status()["rejected"] == rejected
    context = final.context()
    json.dumps(context)
    assert 0.0 <= context["acceptance_rate"] <= 1.0
    assert len(final.runs) == 120


def test_threaded_writers_preserve_every_run(tmp_path):
    path = str(tmp_path / "learning.json")
    errors = []

    def worker(index):
        try:
            store = LearningStore(path)
            for step in range(5):
                run_id = store.begin_run(
                    f"thread-{index}-{step}", "plan", tools=["trim_clip"])
                store.record_feedback(run_id, True)
        except Exception as exc:  # noqa: BLE001 - surfaced by assertion
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(index,))
               for index in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    final = LearningStore(path)
    assert len(final.runs) == 20
    assert final.status()["decisions"] == 20
    assert not os.path.exists(path + ".lock")


def test_stale_lock_is_recovered(tmp_path):
    path = str(tmp_path / "learning.json")
    lock = path + ".lock"
    with open(lock, "w", encoding="utf-8") as handle:
        handle.write("stale")
    old = 1_600_000_000
    os.utime(lock, (old, old))
    store = LearningStore(path)
    run_id = store.begin_run("after stale", "plan")
    store.record_feedback(run_id, True)
    assert store.status()["accepted"] == 1
    assert not os.path.exists(lock)


def test_oversized_text_is_bounded(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    run_id = store.begin_run(
        "request " + "x" * 10000, "summary " + "y" * 10000,
        tools=["trim_clip"], changes=["ch " + "z" * 5000],
        critic={"weighted": 7.5})
    store.record_feedback(run_id, True, "note " + "n" * 5000)
    run = LearningStore(str(tmp_path / "learning.json")).runs[0]
    assert len(run["request"]) <= 2000
    assert len(run["summary"]) <= 2000
    assert len(run["note"]) <= 1000
    assert len(run["changes"][0]) <= 300


def test_unicode_notes_survive_round_trip(tmp_path):
    path = str(tmp_path / "learning.json")
    store = LearningStore(path)
    run_id = store.begin_run("तनाव कम करो", "काट छाँट", tools=["trim_clip"])
    store.record_feedback(run_id, True, "यही रखो — भावना बची रहे")
    run = LearningStore(path).runs[0]
    assert run["request"] == "तनाव कम करो"
    assert "भावना" in run["note"]


def test_learning_context_is_bounded_after_many_accepts(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    for index in range(30):
        run_id = store.begin_run(
            f"accepted {index}", "trim", tools=["trim_clip"],
            style={"pace": "fast"})
        store.record_feedback(run_id, True)
    context = store.context(limit=5)
    assert len(context["successful_edits"]) == 5
    assert context["successful_edits"][-1]["request"] == "accepted 29"
    assert context["acceptance_rate"] == 1.0


def test_skill_file_corrupt_and_relative_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    skill_path = tmp_path / "editor_skills.json"
    skill_path.write_text("broken {", encoding="utf-8")
    library = SkillLibrary("editor_skills.json")
    assert library.weight("hook") == 1.0
    library.record(["trim_clip"], True)
    assert (tmp_path / "editor_skills.json").is_file()
    assert SkillLibrary("editor_skills.json").weight("hook") > 1.0


def test_custom_skill_instruction_is_bounded(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    skill = library.add_custom(
        "long", "x" * 5000, ["trim_clip"])
    assert len(skill.instruction) <= 1200


def test_learning_is_per_project(tmp_path):
    project_a = str(tmp_path / "a.json")
    project_b = str(tmp_path / "b.json")
    store_a = LearningStore.load(project_a)
    run_id = store_a.begin_run("a", "plan", tools=["trim_clip"])
    store_a.record_feedback(run_id, True)
    SkillLibrary.load(project_a).record(["trim_clip"], True)
    assert SkillLibrary.load(project_a).weight("hook") > 1.0
    assert SkillLibrary.load(project_b).weight("hook") == 1.0
    assert LearningStore.load(project_b).status()["decisions"] == 0


def test_repeated_feedback_reorders_skill_brief(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    for _ in range(20):
        library.record(["insert_broll"], True)
    for _ in range(20):
        library.record(["set_transition"], False)
    brief = library.scored_brief(5)
    assert "COVERAGE" in brief
    assert "TRANSITIONS" not in brief
    from core.agent.planner import build_prompt
    prompt = build_prompt("edit", {"skills": library.context(5),
                                   "learning": {}})
    assert "COVERAGE" in prompt
    assert "2.0" in prompt or "1.0" in prompt


def test_custom_skill_enters_planner_context(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    library.add_custom(
        "comic-punch", "Punch in on the strongest panel line.",
        ["set_keyframes"], category="Comic")
    library.set_weight("comic-punch", 1.6)
    context = library.context(5)
    assert any(item["id"] == "comic-punch" for item in context["top"])
    from core.agent.planner import build_prompt
    prompt = build_prompt("edit", {"skills": context, "learning": {}})
    assert "Punch in on the strongest panel line" in prompt


def test_every_timeline_tool_is_covered_by_a_skill():
    from core.agent.skills import SKILLS
    from core.agent.tools import TOOL_NAMES
    covered = set()
    for skill in SKILLS:
        covered.update(skill.tools)
    missing = set(TOOL_NAMES) - covered
    assert not missing, f"tools without a skill: {sorted(missing)}"
    unknown = covered - set(TOOL_NAMES)
    assert not unknown, f"skills reference unknown tools: {sorted(unknown)}"


def test_repeated_rejection_creates_caution(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    for _ in range(2):
        run_id = store.begin_run("wipe", "plan", tools=["set_transition"])
        store.record_feedback(run_id, False, "Too Many Wipes")
    context = store.context()
    assert context["cautions"]
    assert context["cautions"][0]["note"] == "too many wipes"
    assert context["cautions"][0]["count"] == 2
    assert context["cautions"][0]["tools"] == ["set_transition"]


def test_bounded_iterative_refinement(tmp_path):
    class SequenceProvider(FakeProvider):
        def __init__(self, payloads):
            super().__init__(payloads[0])
            self.payloads = list(payloads)

        def generate_text(self, prompt, system_prompt=None):
            self.prompts.append(prompt)
            return self.payloads.pop(0) if self.payloads else '{"summary":"done","message":"done","steps":[]}'

    timeline = _timeline()
    first = json.dumps({
        "summary": "trim", "message": "trim",
        "steps": [{"tool": "trim_clip",
                   "args": {"clip_id": timeline.clips[0].id,
                            "start": 0, "end": 4}}]})
    second = json.dumps({"summary": "done", "message": "done", "steps": []})
    provider = SequenceProvider([first, second])
    project = Project(name="rounds")
    result = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "round_session"))).run(
        "trim once", project, timeline,
        max_rounds=2,
        constraints={"target_duration": 4, "duration_tolerance": 1})
    assert result.rounds == 2
    assert len(provider.prompts) == 2
    assert len(result.changes) == 1
    assert (tmp_path / "round_session" / "round_2.json").exists()


def test_invalid_filler_model_is_a_tool_error_not_a_crash():
    from core.agent.tools import apply_patch
    timeline = Timeline()
    timeline.add(TimelineClip("a.wav", 0, 3, track=2, role="audio",
                              media_type="audio"))
    clip = timeline.clips[0]
    result = apply_patch(timeline, [{
        "tool": "mute_fillers",
        "args": {"clip_id": clip.id, "model": "huge"},
    }])
    assert not result.ok
    assert "mute_fillers model" in result.errors[0]


def test_caption_collision_sweep_removes_triple_overlap():
    from core.agent.quality import repair_caption_collisions
    timeline = Timeline()
    for index in range(4):
        clip = TimelineClip("", 0, 1, track=3, role="caption",
                            media_type="caption", text=str(index))
        clip.start = 0.5
        timeline.add(clip)
    assert repair_caption_collisions(timeline) == 3
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    assert len(captions) == 1


def test_patch_keeps_valid_steps_when_one_step_is_invalid():
    from core.agent.tools import apply_patch
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    clip = timeline.clips[0]
    result = apply_patch(timeline, [
        {"tool": "trim_clip", "args": {"clip_id": clip.id, "end": 4}},
        {"tool": "not_a_tool", "args": {}},
    ], continue_on_error=True)
    assert not result.ok
    assert result.timeline.clips[0].duration == 4
    assert result.changes


def test_candidate_ranking_prefers_target_duration(tmp_path):
    class Sequence(FakeProvider):
        def __init__(self, payloads):
            super().__init__(payloads[0])
            self.payloads = list(payloads)

        def generate_text(self, prompt, system_prompt=None):
            self.prompts.append(prompt)
            return self.payloads.pop(0)

    timeline = _timeline()
    clip_id = timeline.clips[0].id
    short = json.dumps({"summary": "short", "message": "short",
                        "steps": [{"tool": "trim_clip",
                                   "args": {"clip_id": clip_id,
                                            "start": 0, "end": 4}}]})
    long = json.dumps({"summary": "long", "message": "long", "steps": []})
    provider = Sequence([short, long])
    agent = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "candidate_session")))
    result = agent.run(
        "make it under 4 seconds", Project(name="rank"),
        timeline, max_candidates=2,
        constraints={"target_duration": 4, "duration_tolerance": 0.1})
    assert result.candidates == 2
    assert result.timeline.duration == 4
    assert (tmp_path / "candidate_session" / "candidates.json").exists()


def test_invalid_wav_is_a_tool_error(tmp_path):
    from core.agent.tools import apply_patch
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not RIFF data")
    timeline = Timeline()
    timeline.add(TimelineClip(str(bad), 0, 3, track=2, role="audio",
                              media_type="audio"))
    result = apply_patch(timeline, [{
        "tool": "auto_trim_silence",
        "args": {"clip_id": timeline.clips[0].id},
    }])
    assert not result.ok
    assert "WAV" in result.errors[0]


def test_delete_beat_ripples_later_clips():
    from types import SimpleNamespace
    from core.agent.tools import apply_patch
    timeline = Timeline()
    for index in range(3):
        segment = SimpleNamespace(id=index + 1)
        timeline.add(TimelineClip(
            "a.mp4", float(index * 2), 2, track=0, role="video",
            original_segment=segment))
    result = apply_patch(timeline, [{
        "tool": "delete_beat", "args": {"segment_id": 2},
    }])
    assert result.ok, result.errors
    assert len(result.timeline.clips) == 2
    assert result.timeline.clips[-1].start == 2.0
    assert result.timeline.duration == 4.0
