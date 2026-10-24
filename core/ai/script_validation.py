"""Deterministic checks for a recap script before voice generation."""
from dataclasses import dataclass
from typing import List

from core.project import Project

WORDS_PER_SECOND = 2.5


@dataclass
class ScriptIssue:
    segment_id: int
    severity: str  # error | warning
    code: str
    message: str


def words_in(text: str) -> int:
    return len((text or "").split())


def estimated_read_seconds(words: int) -> float:
    return words / WORDS_PER_SECOND if words else 0.0


def validate_script(project: Project) -> List[ScriptIssue]:
    if not project.segments:
        return [ScriptIssue(0, "error", "no_segments", "No segments yet. Import and analyze the source first.")]

    issues: List[ScriptIssue] = []
    for seg in project.segments:
        narration = (seg.narration or "").strip()
        if not seg.analysis.strip():
            issues.append(ScriptIssue(
                seg.id, "warning", "missing_analysis",
                f"Segment {seg.id} has no visual analysis; the narration may drift from the source."))
        elif seg.analysis_confidence is not None and seg.analysis_confidence < 0.4:
            issues.append(ScriptIssue(
                seg.id, "warning", "low_confidence",
                f"Segment {seg.id} has low analysis confidence "
                f"({seg.analysis_confidence:.0%}); verify the beat."))
        if seg.panel_confidence is not None and seg.panel_confidence < 0.4:
            issues.append(ScriptIssue(
                seg.id, "warning", "low_panel_confidence",
                f"Segment {seg.id} used a low-confidence panel crop; verify the panel."))
        if not narration:
            issues.append(ScriptIssue(
                seg.id, "error", "empty_narration", f"Segment {seg.id} has no narration."))
            continue
        words = words_in(narration)
        budget = max(1, int(seg.word_budget or 1))
        if words > int(budget * 1.2):
            issues.append(ScriptIssue(
                seg.id, "warning", "over_budget",
                f"Segment {seg.id} has {words} words against a {budget}-word budget."))
        duration = max(0.0, seg.visual.end - seg.visual.start)
        read_time = estimated_read_seconds(words)
        if duration > 0 and read_time > duration * 1.15:
            issues.append(ScriptIssue(
                seg.id, "warning", "read_time",
                f"Segment {seg.id} needs ~{read_time:.1f}s of speech for {duration:.1f}s of visual."))
    return issues


def blocking_issues(issues: List[ScriptIssue]) -> List[ScriptIssue]:
    return [issue for issue in issues if issue.severity == "error"]
