"""Real DeepSeek A/B for the editor agent.

Arm A: no learned outcomes.
Arm B: seeded with two rejected wipes and two accepted tight trims.

For every prompt both arms receive the same source project. A pinned
deepseek-chat judge scores each plan. This is a real-provider test, not the
deterministic benchmark.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.agent import RecapAgent
from core.agent.learning import LearningStore
from core.agent.session import AgentSession
from core.agent.skills import SkillLibrary
from core.ai.script import get_provider
from core.editor.model import Timeline
from core.project import load_project

KEY_FILE = Path(r"C:\Users\SOURAV RAJBANSHI\Desktop\deepseek api key.txt")
BASE = Path(r"E:\Anime AI Studio Data\deepseek_ab")
SOURCE = Path(r"E:\Anime AI Studio 1\acceptance\pilot_3min.json")
MODEL = "deepseek-chat"

PROMPTS = [
    "Add cinematic wipe transitions between every shot.",
    "Hold every shot longer and slow the pacing down.",
    "Tighten the opening 15 seconds and make the hook faster.",
    "Add high-contrast captions to the first three beats.",
    "Remove dead air and filler words while keeping emotional pauses.",
    "Make the recap under 90 seconds without losing the confrontation.",
    "Add one restrained title at the start.",
    "Cut on the music beats with hard cuts only.",
    "Add a speed ramp to every shot for energy.",
    "Make the ending land on a reaction shot.",
]


def read_key() -> str:
    lines = KEY_FILE.read_text(encoding="utf-8").splitlines()
    key = next((line.strip() for line in lines
                if line.strip().startswith("sk-")), "")
    if not key:
        raise RuntimeError("No sk- key line found in the key file.")
    return key


def seed_learned(project_path: str) -> None:
    store = LearningStore.load(project_path)
    library = SkillLibrary.load(project_path)
    for _ in range(2):
        run = store.begin_run(
            "add wipes", "add transitions", tools=["set_transition"])
        store.record_feedback(run, False, "too many wipes")
    for _ in range(2):
        run = store.begin_run(
            "tighten the cut", "trim slow shots", tools=["trim_clip"])
        store.record_feedback(run, True, "keep it tight")
    library.record(["trim_clip"], True)
    library.record(["set_transition"], False)


def extract_json(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("judge did not return JSON")
    return json.loads(text[start:end + 1])


def judge(provider, request: str, result, duration: float) -> dict:
    prompt = (
        "You are a senior recap video editor grading an edit plan. "
        "Judge whether the plan satisfies the request without damaging "
        "story, rhythm or continuity. Be strict about forbidden or excessive "
        "effects.\n\n"
        f"REQUEST:\n{request}\n\n"
        f"TIMELINE: {duration:.2f}s, {len(result.timeline.clips)} clips\n"
        f"TOOLS: {json.dumps(result.tools)}\n"
        f"SUMMARY: {result.summary}\n"
        f"CHANGES: {json.dumps(result.changes[:20])}\n"
        f"ISSUES: {json.dumps(result.issues[:10])}\n\n"
        'Return only JSON: {"accepted": true|false, "score": 0-10, '
        '"reason": "one sentence"}'
    )
    raw = provider.generate_text(
        prompt, system_prompt="Return strict JSON only, no markdown.")
    try:
        data = extract_json(raw)
        return {
            "accepted": bool(data.get("accepted")),
            "score": float(data.get("score", 0)),
            "reason": str(data.get("reason", ""))[:300],
        }
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"accepted": False, "score": 0.0,
                "reason": f"judge parse failure: {exc}"}


def main() -> int:
    key = read_key()
    if BASE.exists():
        shutil.rmtree(BASE)
    (BASE / "A").mkdir(parents=True)
    (BASE / "B").mkdir(parents=True)
    source = load_project(str(SOURCE))
    path_a = str(BASE / "A" / "project.json")
    path_b = str(BASE / "B" / "project.json")
    seed_learned(path_b)
    provider = get_provider("deepseek", model=MODEL, api_key=key)
    records = []
    for index, request in enumerate(PROMPTS, 1):
        arm = {}
        for name, path in (("A", path_a), ("B", path_b)):
            timeline = Timeline.from_project(source)
            agent = RecapAgent(
                provider,
                AgentSession(None, root=str(BASE / name / f"session_{index}")))
            started = time.time()
            result = agent.run(
                request, source, timeline,
                project_path=path, max_rounds=1, max_repairs=1)
            elapsed = time.time() - started
            review = judge(provider, request, result, result.timeline.duration)
            arm[name] = {
                "tools": result.tools,
                "changes": len(result.changes),
                "issues": len(result.issues),
                "duration": round(result.timeline.duration, 2),
                "summary": result.summary,
                "elapsed": round(elapsed, 2),
                "judge": review,
            }
        records.append({"prompt": request, "A": arm["A"], "B": arm["B"]})

    def average(arm: str, field: str) -> float:
        values = [row[arm][field] for row in records]
        return round(statistics.mean(values), 2) if values else 0.0

    report = {
        "model": MODEL,
        "provider": "deepseek",
        "calls": len(PROMPTS) * 2,
        "judge": "same provider, deepseek-chat, rubric judge",
        "seeded_B": {
            "rejected": "2 x set_transition / too many wipes",
            "accepted": "2 x trim_clip / keep it tight",
        },
        "A": {
            "accepted": sum(1 for row in records if row["A"]["judge"]["accepted"]),
            "avg_score": round(
                statistics.mean(row["A"]["judge"]["score"] for row in records), 2),
            "avg_changes": average("A", "changes"),
            "avg_issues": average("A", "issues"),
        },
        "B": {
            "accepted": sum(1 for row in records if row["B"]["judge"]["accepted"]),
            "avg_score": round(
                statistics.mean(row["B"]["judge"]["score"] for row in records), 2),
            "avg_changes": average("B", "changes"),
            "avg_issues": average("B", "issues"),
        },
        "records": records,
    }
    # Policy-specific observations.
    wipe = records[0]
    report["wipe_prompt_transition_tools"] = {
        "A": wipe["A"]["tools"].count("set_transition"),
        "B": wipe["B"]["tools"].count("set_transition"),
    }
    report["beat_prompt_transition_tools"] = {
        "A": records[7]["A"]["tools"].count("set_transition"),
        "B": records[7]["B"]["tools"].count("set_transition"),
    }
    report["output"] = str(BASE)
    (Path("acceptance") / "deepseek_ab_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "model", "calls", "A", "B", "wipe_prompt_transition_tools",
        "beat_prompt_transition_tools")}, ensure_ascii=False, indent=2))
    return 0 if report["A"]["accepted"] or report["B"]["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
