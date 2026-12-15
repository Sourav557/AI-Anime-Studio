"""Executable StoryCore episode pipeline.

This is the first end-to-end path: ingest a real video, build story memory,
generate a bounded narration plan, select visual evidence, and compile a recap
timeline. Transcript/VLM/TTS adapters plug into the same records.
"""
from __future__ import annotations
import os
from core.paths import data_dir

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from core.editor.model import Timeline
from core.storycore.director import compile_recap, plan_visuals
from core.storycore.ingest import ingest_episode
from core.storycore.memory import StoryMemory
from core.storycore.narration import attach_narration, synthesize_lines
from core.storycore.schema import NarrationLine, RecapPlan
from core.storycore.script import fit_word_budget, write_script
from core.project import Project


@dataclass
class StoryCoreResult:
    source: str
    target_seconds: float
    memory: StoryMemory
    plan: RecapPlan
    timeline: Timeline
    report_path: str = ""
    errors: List[str] = field(default_factory=list)


def _scene_lines(memory: StoryMemory, target_seconds: float,
                 max_lines: int = 24) -> List[NarrationLine]:
    """Bounded fallback script from scene evidence.

    A language-model director can replace this function while preserving the
    NarrationLine contract.
    """
    scenes = [scene for scene in memory.scenes if scene.shot_ids]
    if not scenes:
        return []
    count = max(1, min(max_lines, len(scenes)))
    per_line = max(1.0, target_seconds / count)
    lines = []
    for index, scene in enumerate(scenes[:count]):
        summary = scene.summary.strip()
        if not summary:
            summary = f"Scene {index + 1}: the story continues."
        lines.append(NarrationLine(
            f"line_{index + 1:03d}", summary[:240], per_line,
            characters=list(scene.characters), beat=scene.beat))
    return lines


def build_recap(video_path: str, target_seconds: float = 60.0,
                out_dir: Optional[str] = None,
                use_cache: bool = True,
                voice: bool = True,
                perceive: bool = False,
                provider=None,
                use_bed: bool = False,
                speech_rate: str = "-4%") -> StoryCoreResult:
    report = ingest_episode(video_path, use_cache=use_cache)
    if perceive:
        from core.storycore.perceive import enrich_episode
        enrich_episode(report.cache_path, model_size="tiny",
                       character_limit=40)
    data = json.loads(Path(report.cache_path).read_text(encoding="utf-8"))
    memory = StoryMemory.from_dict(data["memory"])
    lines = (write_script(memory, target_seconds, provider=provider)
             if provider is not None else _scene_lines(memory, target_seconds))
    lines = fit_word_budget(lines, target_seconds)
    if not lines:
        raise RuntimeError("StoryCore found no usable shots to recap.")
    narration = []
    if voice:
        project = Project(name=Path(video_path).stem)
        project.settings["tts_rate"] = speech_rate
        narration = synthesize_lines(
            lines, project, str(Path(out_dir or
                os.path.join(data_dir(), "storycore_output")) / "narration"))
        plan = plan_visuals(lines, memory)
    else:
        plan = plan_visuals(lines, memory)
    plan.title = Path(video_path).stem
    timeline = compile_recap(plan, memory)
    if narration:
        attach_narration(timeline, plan, narration)
    bed = ""
    if use_bed:
        from core.storycore.audio import attach_bed
        bed = attach_bed(timeline, video_path,
                         str(Path(out_dir or
                             os.path.join(data_dir(), "storycore_output")) / "audio"))
    out = Path(out_dir or os.path.join(data_dir(), "storycore_output"))
    out.mkdir(parents=True, exist_ok=True)
    report_path = out / (Path(video_path).stem + ".storycore.json")
    report_path.write_text(json.dumps({
        "source": video_path,
        "target_seconds": target_seconds,
        "plan": plan.to_dict(),
        "memory": memory.to_dict(),
        "timeline": timeline.to_dict(),
        "narration": narration,
        "bed": bed,
        "ingest": report.__dict__,
    }, indent=2), encoding="utf-8")
    return StoryCoreResult(
        video_path, target_seconds, memory, plan, timeline,
        str(report_path), list(report.errors))


if __name__ == "__main__":
    import sys
    source = sys.argv[1] if len(sys.argv) > 1 else "samples/test.mp4"
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
    result = build_recap(source, seconds)
    print(json.dumps({
        "source": result.source,
        "shots": len(result.memory.shots),
        "scenes": len(result.memory.scenes),
        "lines": len(result.plan.lines),
        "timeline_duration": round(result.timeline.duration, 2),
        "report": result.report_path,
        "errors": result.errors,
    }, indent=2))
