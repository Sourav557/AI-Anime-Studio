"""Unified director/script/editor/audio agent facade.

This composes the existing deterministic modules rather than replacing them.
Every stage returns a report entry so callers can show what happened.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.agent.autopilot import add_music_bed, add_sfx_cues, auto_edit
from core.ai.script import generate_segment_narration, generate_story_outline
from core.agent.memory import SeriesMemory


@dataclass
class StageResult:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class SuiteReport:
    stages: list[StageResult] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.stages.append(StageResult(name, ok, detail))

    def summary(self) -> str:
        return "; ".join(
            f"{item.name}={'ok' if item.ok else 'failed'}"
            + (f" ({item.detail})" if item.detail else "")
            for item in self.stages)


class CreativeAgentSuite:
    def __init__(self, project, timeline, provider=None,
                 project_path: str = ""):
        self.project = project
        self.timeline = timeline
        self.provider = provider
        self.project_path = project_path

    def director(self, report: SuiteReport) -> str:
        if self.provider is None:
            raise ValueError("director stage requires an LLM provider")
        outline = generate_story_outline(self.project, self.provider)
        report.add("director", True, "outline generated")
        return outline

    def script(self, report: SuiteReport) -> None:
        if self.provider is None:
            raise ValueError("script stage requires an LLM provider")
        memory = SeriesMemory.load(self.project_path or None, self.project)
        generate_segment_narration(
            self.project, self.provider, memory=memory,
            project_path=self.project_path)
        report.add("script", True, f"{len(self.project.segments)} segments")

    def editor(self, report: SuiteReport):
        self.timeline = auto_edit(
            self.timeline, self.project,
            title=str(getattr(self.project, "name", "") or ""))
        report.add("editor", True, "rough cut assembled")
        return self.timeline

    def audio(self, report: SuiteReport) -> None:
        music = add_music_bed(self.timeline, self.project)
        cues = add_sfx_cues(self.timeline, self.project)
        report.add("audio", True, f"music={music}; sfx={cues}")

    def run(self, stages=("editor", "audio")) -> SuiteReport:
        report = SuiteReport()
        for name in stages:
            try:
                if name == "director":
                    self.director(report)
                elif name == "script":
                    self.script(report)
                elif name == "editor":
                    self.editor(report)
                elif name == "audio":
                    self.audio(report)
                else:
                    report.add(name, False, "unknown stage")
            except Exception as exc:
                report.add(name, False, str(exc))
                raise
        return report
