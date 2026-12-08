"""Multi-project edit, render, QC and learning comparison.

Uses the native director for deterministic edits and DeepSeek (if key file
exists) for fresh-vs-learned comparisons. Never prints the key.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.agent import RecapAgent
from core.agent.learning import LearningStore
from core.agent.qc import inspect_export
from core.agent.session import AgentSession
from core.agent.skills import SkillLibrary
from core.agent.visual_direction import analyze_image
from core.ai.native_provider import NativeEditorProvider
from core.ai.script import get_provider
from core.editor.model import Timeline
from core.editor.render import render_timeline
from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import load_project

BASE = Path(r"E:\Anime AI Studio Data\multi_project_test")
KEY_FILE = Path(r"C:\Users\SOURAV RAJBANSHI\Desktop\deepseek api key.txt")
PROJECTS = [
    ("original", Path("acceptance/original_comic.json"),
     "Add one restrained title at the start."),
    ("full_chapter", Path("acceptance/full_chapter_clean.json"),
     "Tighten the opening 15 seconds and add high-contrast captions to the first three beats."),
    ("pilot", Path("acceptance/pilot_3min.json"),
     "Remove dead air and make the recap under 60 seconds."),
]
LIMIT = 45.0
WIDTH, HEIGHT = 540, 960


def key() -> str:
    if not KEY_FILE.exists():
        return ""
    for line in KEY_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("sk-"):
            return line.strip()
    return ""


def settings(project):
    values = dict(project.settings)
    values.update({"width": WIDTH, "height": HEIGHT, "fps": 25,
                   "quality_preset": "Draft", "encoder": "libx264",
                   "video_bitrate": "", "audio_codec": "aac",
                   "audio_bitrate": "128k"})
    return values


def render(timeline, project, path, label):
    sliced = timeline.slice_range(0.0, min(LIMIT, timeline.duration))
    render_timeline(sliced, str(path), settings(project),
                    work_dir=str(BASE / f"work_{label}"))
    return inspect_export(str(path), expected_width=WIDTH,
                          expected_height=HEIGHT)


def frames(path, label):
    directory = BASE / f"frames_{label}"
    directory.mkdir(parents=True, exist_ok=True)
    out = []
    duration = max(0.4, float(probe(str(path)).get("duration", 1.0) or 1.0))
    times = (min(1.0, duration * 0.25), duration * 0.5,
             max(0.2, duration - 1.0))
    for index, at in enumerate(times):
        frame = directory / f"{index}.jpg"
        try:
            run_ffmpeg(["-ss", f"{at:.3f}", "-i", str(path),
                        "-frames:v", "1", "-q:v", "3", "-y", str(frame)])
        except Exception:
            continue
        if frame.exists():
            signal = analyze_image(str(frame))
            if signal:
                out.append(signal.as_dict())
    return out


def seed(project_path: str):
    store = LearningStore.load(project_path)
    library = SkillLibrary.load(project_path)
    for _ in range(2):
        run = store.begin_run("add wipes", "transitions",
                              tools=["set_transition"])
        store.record_feedback(run, False, "too many wipes")
    for _ in range(2):
        run = store.begin_run("tighten", "trim",
                              tools=["trim_clip"])
        store.record_feedback(run, True, "keep it tight")
    library.record(["set_transition"], False)
    library.record(["trim_clip"], True)


def learned_compare(provider, project, timeline, name):
    path_a = str(BASE / f"{name}_A.json")
    path_b = str(BASE / f"{name}_B.json")
    seed(path_b)
    prompt = "Tighten the opening and remove weak pauses."
    rows = {}
    for label, path in (("fresh", path_a), ("learned", path_b)):
        agent = RecapAgent(provider, AgentSession(
            None, root=str(BASE / f"ds_{name}_{label}")))
        result = agent.run(prompt, project, timeline,
                           project_path=path, max_candidates=1)
        rows[label] = {
            "tools": result.tools,
            "changes": len(result.changes),
            "issues": result.issues,
            "duration": result.timeline.duration,
            "summary": result.summary,
            "run_id": result.run_id,
        }
    return rows


def main() -> int:
    if BASE.exists():
        shutil.rmtree(BASE)
    BASE.mkdir(parents=True)
    deep_key = key()
    provider = (get_provider("deepseek", model="deepseek-chat",
                             api_key=deep_key) if deep_key else None)
    report = {"projects": [], "deepseek": [], "limit_seconds": LIMIT}
    for name, project_file, prompt in PROJECTS:
        project = load_project(str(project_file))
        timeline = Timeline.from_project(project)
        baseline = BASE / f"{name}_baseline.mp4"
        edited = BASE / f"{name}_edited.mp4"
        baseline_qc = render(timeline, project, baseline, f"{name}_baseline")
        agent = RecapAgent(NativeEditorProvider(), AgentSession(
            None, root=str(BASE / f"native_{name}")))
        started = time.time()
        result = agent.run(prompt, project, timeline,
                           project_path=str(BASE / f"{name}_native.json"))
        edit_time = time.time() - started
        edited_qc = render(result.timeline, project, edited, f"{name}_edited")
        entry = {
            "name": name,
            "project": str(project_file),
            "prompt": prompt,
            "plan_summary": result.summary,
            "tools": result.tools,
            "changes": len(result.changes),
            "issues": result.issues,
            "edit_seconds": round(edit_time, 2),
            "baseline": baseline_qc.as_dict(),
            "edited": edited_qc.as_dict(),
            "baseline_frames": frames(baseline, f"{name}_baseline"),
            "edited_frames": frames(edited, f"{name}_edited"),
        }
        report["projects"].append(entry)
        if provider is not None:
            report["deepseek"].append({
                "name": name,
                "prompt": "Tighten the opening and remove weak pauses.",
                "comparison": learned_compare(provider, project, timeline, name),
            })
    Path("acceptance/multi_project_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for p in report["projects"]:
        print(p["name"], "changes", p["changes"],
              "base_qc", p["baseline"]["ok"], "edit_qc", p["edited"]["ok"],
              "duration", p["baseline"]["duration"], "->",
              p["edited"]["duration"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
