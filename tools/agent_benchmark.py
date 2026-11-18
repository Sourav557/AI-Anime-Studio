"""End-to-end benchmark for the recap autopilot."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dataclasses import dataclass, field
from typing import Any, Dict, List

from core.agent.agent import RecapAgent
from core.agent.heuristic import critique_heuristic
from core.agent.session import AgentSession
from core.editor.model import Timeline, TimelineClip
from core.project import Project


class ScriptedProvider:
    """Deterministic planner/critic used to benchmark the agent harness."""

    def __init__(self, plan: Dict[str, Any], critic: Dict[str, Any] | None = None):
        self.plan = plan
        self.critic = critic or {
            "scores": {"emotion": 8, "story": 8, "rhythm": 8,
                       "eye_trace": 8, "screen_direction": 8, "spatial": 8},
            "verdict": "pass", "issues": [], "suggestions": [],
        }

    def generate_text(self, prompt, system_prompt=None):
        return json.dumps(self.plan)

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return json.dumps(self.critic)


@dataclass
class BenchmarkResult:
    name: str
    seconds: float
    changes: List[str] = field(default_factory=list)
    issues: List[Dict[str, Any]] = field(default_factory=list)
    critic: Dict[str, Any] | None = None
    session_dir: str = ""
    report: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "seconds": round(self.seconds, 2),
            "changes": self.changes,
            "issues": self.issues,
            "critic": self.critic,
            "session_dir": self.session_dir,
            "report": self.report,
        }


def build_timeline(source: str) -> Timeline:
    timeline = Timeline(name="Autopilot benchmark")
    starts = 0.0
    for index, duration in enumerate((1.2, 3.8, 2.4, 5.1, 1.9)):
        timeline.add(TimelineClip(
            source, start=starts, duration=duration,
            in_point=starts, name=f"clip {index + 1}"))
        starts += duration
    return timeline


def plans_for(timeline: Timeline) -> List[Dict[str, Any]]:
    ids = [clip.id for clip in timeline.clips]
    return [
        {
            "name": "tighten",
            "prompt": "Tighten this cut to 4 seconds.",
            "constraints": {
                "target_duration": 4, "duration_tolerance": 0.1,
                "require_rhythm_variation": True},
            "plan": {
                "summary": "Keep the first shot and trim to four seconds.",
                "message": "Trimmed to 4.0 seconds.",
                "steps": [
                    *[{"tool": "delete_clip", "args": {"clip_id": clip_id}}
                      for clip_id in ids[1:]],
                    {"tool": "trim_clip",
                     "args": {"clip_id": ids[0], "start": 0, "end": 4}},
                ],
            },
        },
        {
            "name": "captions",
            "prompt": "Add a bold hook caption.",
            "constraints": {"require_rhythm_variation": True},
            "plan": {
                "summary": "Add a hook caption.",
                "message": "Added a hook caption.",
                "steps": [
                    {"tool": "add_caption",
                     "args": {"text": "He should not have opened that door.",
                              "start": 0, "duration": 2}},
                ],
            },
        },
        {
            "name": "title",
            "prompt": "Add a centered episode title.",
            "constraints": {"require_rhythm_variation": True},
            "plan": {
                "summary": "Add a title card.",
                "message": "Added a title card.",
                "steps": [
                    {"tool": "add_title",
                     "args": {"text": "Episode 1", "start": 0,
                              "duration": 2, "preset": "big_center"}},
                ],
            },
        },
    ]


def run_benchmark(source: str, vision: bool = True,
                  provider_name: str = "fake", model: str | None = None,
                  base_url: str | None = None,
                  vision_provider_name: str | None = None,
                  vision_model: str | None = None,
                  heuristic_critic: bool = False) -> Dict[str, Any]:
    base = tempfile.mkdtemp(prefix="agent_benchmark_")
    results: List[BenchmarkResult] = []
    for name in ("tighten", "captions", "title"):
        timeline = build_timeline(source)
        task = next(
            item for item in plans_for(timeline) if item["name"] == name)
        project = Project(name="Autopilot benchmark")
        if provider_name == "fake":
            provider = ScriptedProvider(task["plan"])
            vision_provider = provider
        else:
            from core.ai.script import get_provider
            provider = get_provider(
                provider_name, model=model, base_url=base_url)
            vision_provider = provider
            if vision_provider_name:
                vision_provider = get_provider(
                    vision_provider_name, model=vision_model,
                    base_url=base_url)
        session = AgentSession(None, root=os.path.join(base, name))
        agent = RecapAgent(provider, session)
        started = time.monotonic()
        result = agent.run(
            task["prompt"], project, timeline,
            style={"pacing": "fast", "bpm": 120,
                   "target_duration": task["constraints"].get(
                       "target_duration")},
            constraints=task["constraints"],
            autopilot=True, enable_vision=vision,
            vision_provider=vision_provider if vision else None,
            max_repairs=1,
            frame_critic=critique_heuristic if heuristic_critic else None)
        elapsed = time.monotonic() - started
        session_files = sorted(os.listdir(session.root))
        results.append(BenchmarkResult(
            name=task["name"], seconds=elapsed,
            changes=result.changes, issues=result.issues,
            critic=result.critic, session_dir=result.session_dir,
            report={
                "artifact_count": len(session_files),
                "artifacts": session_files,
                "duration": round(result.timeline.duration, 2),
                "clips": len(result.timeline.clips),
            }))
    return {
        "provider": provider_name,
        "model": model or "",
        "vision_provider": vision_provider_name or provider_name,
        "vision_model": vision_model or model or "",
        "vision": vision,
        "heuristic_critic": heuristic_critic,
        "tasks": [item.as_dict() for item in results],
        "passed": all(not any(
            issue.get("severity") == "error" for issue in item.issues)
            for item in results),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="samples/test.mp4")
    parser.add_argument("--provider", default="fake")
    parser.add_argument("--model", default="")
    parser.add_argument("--vision-provider", default="")
    parser.add_argument("--vision-model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--no-vision", action="store_true")
    parser.add_argument("--heuristic-critic", action="store_true")
    parser.add_argument("--report", default="dist/release/agent_benchmark.json")
    args = parser.parse_args()
    if not os.path.exists(args.source):
        raise SystemExit(f"Source not found: {args.source}")
    report = run_benchmark(
        args.source, vision=not args.no_vision,
        provider_name=args.provider, model=args.model or None,
        base_url=args.base_url or None,
        vision_provider_name=args.vision_provider or None,
        vision_model=args.vision_model or None,
        heuristic_critic=args.heuristic_critic)
    os.makedirs(os.path.dirname(args.report) or ".", exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
