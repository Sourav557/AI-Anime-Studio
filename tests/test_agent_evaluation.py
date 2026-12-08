"""Independent rubric evaluation and profile isolation."""
from types import SimpleNamespace

from core.agent.evaluation import EvalCase, load_cases, score_result
from core.agent.profile import SeriesProfile
from core.editor.model import Timeline


def test_rubric_reports_missing_and_forbidden_tools():
    timeline = Timeline()
    timeline.add(__import__("core.editor.model", fromlist=["TimelineClip"]).TimelineClip("a.mp4", 0, 30))
    result = SimpleNamespace(tools=["set_transition"], issues=[], changes=["x"], timeline=timeline)
    case = EvalCase("x", "make it", required_tools=("trim_clip",),
                    forbidden_tools=("set_transition",), min_changes=1)
    scored = score_result(case, result)
    assert not scored.passed
    assert any("required" in reason for reason in scored.reasons)
    assert any("forbidden" in reason for reason in scored.reasons)


def test_exported_eval_cases_load():
    cases = load_cases("acceptance/agent_eval_cases.json")
    assert len(cases) == 5
    assert all(case.prompt for case in cases)


def test_series_profile_is_shared_and_isolated(tmp_path):
    project = str(tmp_path / "ep1.json")
    profile = SeriesProfile.load(project)
    profile.data["series"] = "Test Series"
    profile.record(True, style={"pace": "fast"}, tools=["trim_clip"],
                   contributor="editor-a")
    profile.record(False, note="no wipes", tools=["set_transition"],
                   contributor="editor-b")
    loaded = SeriesProfile.load(project)
    context = loaded.context()
    assert context["preferred_style"]["pace"] == "fast"
    assert "no wipes" in context["cautions"]
    assert set(context["contributors"]) == {"editor-a", "editor-b"}
    assert loaded.path == profile.path


def test_series_profile_does_not_leak_to_another_folder(tmp_path):
    a = SeriesProfile.load(str(tmp_path / "a" / "ep1.json"))
    a.record(True, style={"pace": "fast"}, tools=["trim_clip"])
    b = SeriesProfile.load(str(tmp_path / "b" / "ep1.json"))
    assert b.context()["preferred_style"] == {}
