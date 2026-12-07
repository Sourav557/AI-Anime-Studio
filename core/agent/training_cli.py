"""Command-line trainer for the in-house editing agent.

Examples:
    python -m core.agent.training_cli status --project "E:/Show/ep1.json"
    python -m core.agent.training_cli runs --project "E:/Show/ep1.json"
    python -m core.agent.training_cli teach --project "E:/Show/ep1.json" \
        --id "comic-punch" --instruction "Punch in on the strongest panel line." \
        --tools set_keyframes,trim_clip --category Comic
    python -m core.agent.training_cli accept --project "E:/Show/ep1.json" \
        --run-id run_ab12cd34ef56 --note "kept the reaction shot"
    python -m core.agent.training_cli weight --project "E:/Show/ep1.json" \
        --id hook --value 1.4
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Iterable, List

from core.agent.learning import LearningStore
from core.agent.skills import SkillLibrary


def _parse_tools(value: str) -> List[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _learning(args) -> LearningStore:
    return LearningStore.load(args.project)


def _library(args) -> SkillLibrary:
    return SkillLibrary.load(args.project)


def _status(args) -> int:
    learning = _learning(args)
    library = _library(args)
    print(json.dumps({
        "learning": learning.status(),
        "skills": library.context(limit=40),
    }, ensure_ascii=False, indent=2))
    return 0


def _runs(args) -> int:
    runs = _learning(args).runs
    if args.pending:
        runs = [run for run in runs if run.get("accepted") is None]
    payload = [{
        "run_id": run.get("run_id"),
        "request": run.get("request"),
        "summary": run.get("summary"),
        "tools": run.get("tools", []),
        "accepted": run.get("accepted"),
        "note": run.get("note", ""),
        "critic_score": run.get("critic_score"),
        "created": run.get("created"),
    } for run in runs[-20:]]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _teach(args) -> int:
    library = _library(args)
    skill = library.add_custom(
        args.id, args.instruction, _parse_tools(args.tools),
        category=args.category)
    print(json.dumps(skill.as_dict(), ensure_ascii=False, indent=2))
    return 0


def _weight(args) -> int:
    library = _library(args)
    value = library.set_weight(args.id, float(args.value))
    print(json.dumps({"id": args.id, "weight": value}, ensure_ascii=False))
    return 0


def _feedback(args, accepted: bool) -> int:
    learning = _learning(args)
    lesson = learning.record_feedback(args.run_id, accepted, args.note)
    library = _library(args)
    touched = library.record(lesson.get("tools", []), accepted)
    print(json.dumps({
        "run_id": args.run_id,
        "accepted": accepted,
        "reward": lesson.get("reward"),
        "skills_updated": touched,
    }, ensure_ascii=False, indent=2))
    return 0


def _reset(args) -> int:
    _library(args).reset()
    print(json.dumps({"reset": True, "project": args.project}))
    return 0


def _skills(args) -> int:
    library = _library(args)
    print(library.scored_brief(args.limit))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Train the in-house anime editing agent.")
    parser.add_argument("--project", required=True,
                        help="Path to the project JSON; learning is stored next to it.")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="Show learning and skill weights")
    status.set_defaults(func=_status)

    runs = sub.add_parser("runs", help="List recent agent runs")
    runs.add_argument("--pending", action="store_true",
                      help="Only runs without an accept/reject decision")
    runs.set_defaults(func=_runs)

    teach = sub.add_parser("teach", help="Add a custom craft skill")
    teach.add_argument("--id", required=True)
    teach.add_argument("--instruction", required=True)
    teach.add_argument("--tools", default="", help="Comma-separated timeline tools")
    teach.add_argument("--category", default="Custom")
    teach.set_defaults(func=_teach)

    weight = sub.add_parser("weight", help="Set one skill weight directly")
    weight.add_argument("--id", required=True)
    weight.add_argument("--value", required=True, type=float)
    weight.set_defaults(func=_weight)

    accept = sub.add_parser("accept", help="Accept a pending run and credit its skills")
    accept.add_argument("--run-id", required=True)
    accept.add_argument("--note", default="")
    accept.set_defaults(func=lambda args: _feedback(args, True))

    reject = sub.add_parser("reject", help="Reject a pending run and penalize its skills")
    reject.add_argument("--run-id", required=True)
    reject.add_argument("--note", default="")
    reject.set_defaults(func=lambda args: _feedback(args, False))

    reset = sub.add_parser("reset", help="Reset learned weights to defaults")
    reset.set_defaults(func=_reset)

    skills = sub.add_parser("skills", help="Print the weighted skill brief")
    skills.add_argument("--limit", type=int, default=40)
    skills.set_defaults(func=_skills)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (KeyError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
