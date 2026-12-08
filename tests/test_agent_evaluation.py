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


def test_preference_ranker_learns_from_candidate_choice(tmp_path):
    from core.agent.preference_ranker import PreferenceRanker
    from core.agent.ranking import PlanScore

    good = {"errors": 0, "duration": 10, "desired": 10,
            "dropped_face": 0.0, "changes": 3}
    bad = {"errors": 2, "duration": 30, "desired": 10,
           "dropped_face": 0.3, "changes": 0}
    ranker = PreferenceRanker(str(tmp_path / "ranker.json"))
    for _ in range(20):
        ranker.learn([good, bad], 0, True)
    assert ranker.predict(good) > ranker.predict(bad)
    reloaded = PreferenceRanker(str(tmp_path / "ranker.json"))
    assert reloaded.predict(good) > reloaded.predict(bad)


def test_ranker_bootstraps_from_historical_runs(tmp_path):
    from core.agent.preference_ranker import PreferenceRanker
    ranker = PreferenceRanker(str(tmp_path / "bootstrap.json"))
    runs = [
        {"accepted": True, "issues": [], "changes": ["a"]},
        {"accepted": False, "issues": [{"severity": "error"}],
         "changes": []},
    ] * 10
    assert ranker.bootstrap_from_runs(runs) == 20
    good = {"errors": 0, "duration_error": 0, "dropped_face": 0,
            "changes": 2, "no_change": 0}
    bad = {"errors": 1, "duration_error": 0, "dropped_face": 0,
           "changes": 0, "no_change": 1}
    assert ranker.predict(good) > ranker.predict(bad)
