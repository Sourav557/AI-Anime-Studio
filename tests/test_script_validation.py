"""Tests for the deterministic script quality gate."""
from core.ai.script_validation import blocking_issues, validate_script, words_in
from core.project import Project, Segment, Visual


def make_segment(seg_id=1, start=0.0, end=5.0, narration="The hero enters.", analysis="A hero enters."):
    return Segment(
        id=seg_id, visual=Visual(start=start, end=end),
        narration=narration, analysis=analysis, word_budget=12)


def test_no_segments_is_blocking():
    issues = validate_script(Project())
    assert issues
    assert blocking_issues(issues)


def test_empty_narration_is_blocking():
    project = Project()
    project.add_segment(make_segment(narration=""))
    assert any(issue.code == "empty_narration" for issue in blocking_issues(validate_script(project)))


def test_over_budget_and_read_time_are_warnings():
    project = Project()
    project.add_segment(make_segment(
        end=1.0,
        narration="one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"))
    issues = validate_script(project)
    codes = {issue.code for issue in issues}
    assert "over_budget" in codes
    assert "read_time" in codes
    assert not blocking_issues(issues)


def test_clean_script_has_no_issues():
    project = Project()
    project.add_segment(make_segment(narration="The hero enters the arena.", analysis="The hero enters."))
    assert validate_script(project) == []
    assert words_in("one two three") == 3
