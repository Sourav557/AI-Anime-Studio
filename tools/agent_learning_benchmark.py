"""Benchmark the learning loop against a deterministic editor preference.

This is a context-adaptation benchmark, not an LLM quality claim.  The fake
planner reads the learned preference section exactly as a real planner would,
and the simulated editor rejects wipes but accepts trims.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from typing import Any, Dict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.agent import RecapAgent
from core.agent.learning import LearningStore
from core.agent.session import AgentSession
from core.agent.skills import SkillLibrary
from core.editor.model import Timeline, TimelineClip
from core.project import Project

BASE = r"E:\Anime AI Studio Data\agent_learning_benchmark"
PROJECT = os.path.join(BASE, "benchmark_project.json")
LEARNING = os.path.join(BASE, "benchmark_project.agent_learning.json")
SKILLS = os.path.join(BASE, "benchmark_project.editor_skills.json")


class TasteProvider:
    def __init__(self):
        self.calls = 0
        self.last_context: Dict[str, Any] = {}

    @staticmethod
    def _learned(prompt: str) -> Dict[str, Any]:
        marker = "LEARNED PREFERENCES (accepted edits and rejected patterns):\n"
        if marker not in prompt:
            return {}
        body = prompt.split(marker, 1)[1]
        body = body.split("\n\nWEIGHTED PROJECT SKILLS", 1)[0]
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {}

    def generate_text(self, prompt, system_prompt=None):
        self.calls += 1
        learned = self._learned(prompt)
        self.last_context = learned
        avoid = json.dumps(learned.get("avoid_edits", []))
        if "set_transition" in avoid or "too many wipes" in avoid:
            tool = "trim_clip"
            summary = "learned: avoid wipes"
        else:
            tool = "set_transition"
            summary = "opening wipe"
        return json.dumps({
            "summary": summary,
            "message": summary,
            "steps": [{"tool": tool, "args": {"clip_id": 1,
                                              "start": 0, "end": 4,
                                              "duration": 0.4}}],
        })

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return self.generate_text(prompt, system_prompt)


def main() -> int:
    if os.path.isdir(BASE):
        shutil.rmtree(BASE)
    os.makedirs(BASE, exist_ok=True)
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    project = Project(name="Learning benchmark")
    provider = TasteProvider()
    agent = RecapAgent(provider, AgentSession(None, root=os.path.join(BASE, "sessions")))
    records = []
    for round_index in range(1, 9):
        result = agent.run(
            "Tighten the opening", project, timeline,
            style={"pace": "fast", "transitions": "minimal"},
            project_path=PROJECT,
            constraints={"target_duration": 4, "duration_tolerance": 1})
        plan_tools = result.tools
        accepted = plan_tools == ["trim_clip"]
        store = LearningStore.load(PROJECT)
        store.record_feedback(
            result.run_id, accepted,
            "keep the trim" if accepted else "too many wipes")
        library = SkillLibrary.load(PROJECT)
        library.record(plan_tools, accepted)
        records.append({
            "round": round_index,
            "tools": plan_tools,
            "summary": result.summary,
            "accepted": accepted,
            "transition_weight": library.weight("transitions"),
            "hook_weight": library.weight("hook"),
            "learned_avoid": provider.last_context.get("avoid_edits", []),
        })

    final = LearningStore.load(PROJECT)
    library = SkillLibrary.load(PROJECT)
    report = {
        "rounds": records,
        "accepted": sum(1 for row in records if row["accepted"]),
        "total": len(records),
        "first_plan": records[0]["tools"],
        "last_plan": records[-1]["tools"],
        "transition_weight": library.weight("transitions"),
        "hook_weight": library.weight("hook"),
        "learning_path": final.path,
        "skills_path": library.path,
        "note": "Simulated preference benchmark; fake planner reads learned context.",
    }
    os.makedirs("acceptance", exist_ok=True)
    with open("acceptance/agent_learning_benchmark.json", "w",
              encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["accepted"] >= 6 else 1


if __name__ == "__main__":
    raise SystemExit(main())
