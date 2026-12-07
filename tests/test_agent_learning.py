"""Learning loop: outcomes change planner context and skill weights."""
import json

import pytest

from core.agent.learning import LearningStore
from core.agent.skills import (
    DEFAULT_WEIGHT, MAX_WEIGHT, MIN_WEIGHT, SkillLibrary,
)


def test_feedback_changes_learning_context(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    run_id = store.begin_run(
        request="tighten the hook", summary="trim opening",
        style={"pace": "fast", "grade": "cinematic"},
        tools=["trim_clip", "add_caption"], skill_ids=["hook", "captions"],
        changes=["trimmed clip 1"], critic={"weighted": 8.0})
    lesson = store.record_feedback(run_id, True, "kept the push-in")
    assert lesson["accepted"] is True
    assert lesson["reward"] > 0
    context = store.context()
    assert context["decisions"] == 1
    assert context["acceptance_rate"] == 1.0
    assert context["preferred_tools"] == ["add_caption", "trim_clip"] or set(
        context["preferred_tools"]) == {"add_caption", "trim_clip"}
    assert context["preferred_style"]["pace"] == "fast"
    assert context["successful_edits"][0]["request"] == "tighten the hook"
    assert context["successful_edits"][0]["note"] == "kept the push-in"


def test_rejected_edits_are_recalled_and_persisted(tmp_path):
    path = tmp_path / "learning.json"
    store = LearningStore(str(path))
    first = store.begin_run("a", "plan a", tools=["trim_clip"])
    store.record_feedback(first, True)
    second = store.begin_run("b", "plan b", tools=["set_transition"])
    store.record_feedback(second, False, "too many wipes")
    reloaded = LearningStore(str(path))
    context = reloaded.context()
    assert context["decisions"] == 2
    assert context["acceptance_rate"] == 0.5
    assert context["avoid_edits"][0]["request"] == "b"
    assert reloaded.status()["accepted"] == 1
    assert reloaded.status()["rejected"] == 1
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["runs"][1]["note"] == "too many wipes"


def test_unknown_run_raises(tmp_path):
    store = LearningStore(str(tmp_path / "learning.json"))
    with pytest.raises(KeyError):
        store.record_feedback("missing", True)


def test_skill_weights_move_with_feedback(tmp_path):
    library = SkillLibrary(str(tmp_path / "skills.json"))
    touched = library.record(["trim_clip", "add_caption"], True)
    assert {"hook", "captions", "cuts"}.issubset(set(touched))
    assert library.weight("hook") > DEFAULT_WEIGHT
    library.record(["set_transition"], False)
    assert library.weight("transitions") < DEFAULT_WEIGHT
    assert MIN_WEIGHT <= library.weight("transitions") <= MAX_WEIGHT
    context = library.context(limit=5)
    assert context["top"]
    assert context["top"][0]["weight"] >= context["top"][-1]["weight"]


def test_custom_skill_can_be_added_and_reset(tmp_path):
    path = tmp_path / "skills.json"
    library = SkillLibrary(str(path))
    skill = library.add_custom(
        "Comic Punch", "Punch in on the panel's strongest line.",
        ["set_keyframes"], category="Comic")
    assert skill.id == "comic-punch"
    assert any(item.id == "comic-punch" for item in library.all_skills())
    with pytest.raises(ValueError):
        library.add_custom("comic-punch", "duplicate", [])
    library.set_weight("comic-punch", 1.8)
    assert library.weight("comic-punch") == 1.8
    library.reset()
    assert library.weight("comic-punch") == DEFAULT_WEIGHT
    assert SkillLibrary(str(path)).weight("comic-punch") == DEFAULT_WEIGHT


def test_training_cli_teaches_and_reports(tmp_path, capsys):
    from core.agent.training_cli import main
    project = str(tmp_path / "ep1.json")
    code = main(["--project", project, "teach", "--id", "Comic Punch",
                 "--instruction", "Hold the strongest panel line.",
                 "--tools", "set_keyframes", "--category", "Comic"])
    assert code == 0
    assert "comic-punch" in capsys.readouterr().out
    assert main(["--project", project, "status"]) == 0
    assert "comic-punch" in capsys.readouterr().out

    bad = main(["--project", project, "weight", "--id", "missing", "--value", "1.2"])
    assert bad == 2
