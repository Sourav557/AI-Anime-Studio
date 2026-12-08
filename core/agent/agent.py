"""Recap-editing agent orchestration."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.agent.beats import detect_source_audio
from core.agent.constraints import ConstraintLedger
from core.agent.coverage import build_blueprint, build_coverage, build_rhythm
from core.agent.continuity import check_continuity
from core.agent.critic import CriticResult, critique_frames
from core.agent.learning import LearningStore
from core.agent.memory import SeriesMemory
from core.agent.profile import SeriesProfile
from core.agent.planner import (
    PLANNER_SYSTEM, PlanError, build_context, build_prompt, parse_plan,
)
from core.agent.proxy import render_proxy_and_frames
from core.agent.safety import assess_overlays
from core.agent.session import AgentSession
from core.agent.skills import SkillLibrary
from core.agent.tools import apply_patch, tool_catalog


@dataclass
class AgentResult:
    plan: Dict[str, Any]
    timeline: Any
    changes: List[str] = field(default_factory=list)
    issues: List[Dict[str, str]] = field(default_factory=list)
    message: str = ""
    summary: str = ""
    session_dir: str = ""
    raw: str = ""
    critic: Dict[str, Any] | None = None
    coverage: Dict[str, Any] | None = None
    blueprint: Dict[str, Any] | None = None
    rhythm: Dict[str, Any] | None = None
    series_memory: Dict[str, Any] | None = None
    continuity: Dict[str, Any] | None = None
    overlay_safety: Dict[str, Any] | None = None
    run_id: str = ""
    rounds: int = 1
    candidates: int = 1
    candidate_scores: List[Dict[str, Any]] = field(default_factory=list)
    chosen_candidate: int = 0
    learning_path: str = ""
    tools: List[str] = field(default_factory=list)
    skill_ids: List[str] = field(default_factory=list)
    learning_context: Dict[str, Any] | None = None
    style: Dict[str, Any] = field(default_factory=dict)
    series_profile: Dict[str, Any] | None = None
    preflight: Dict[str, Any] | None = None


class RecapAgent:
    def __init__(self, provider, session: AgentSession | None = None):
        self.provider = provider
        self.session = session

    def _plan(self, prompt: str, context: Dict[str, Any]) -> str:
        if hasattr(self.provider, "plan_edit"):
            return json.dumps(
                self.provider.plan_edit(prompt, context), ensure_ascii=False)
        raw = self.provider.generate_text(
            build_prompt(prompt, context), system_prompt=PLANNER_SYSTEM)
        try:
            parse_plan(raw)
            return raw
        except (PlanError, ValueError) as exc:
            retry_prompt = (
                build_prompt(prompt, context)
                + "\n\nYour previous response was invalid JSON: "
                + str(exc)
                + "\nReturn only the JSON object. No markdown, no prose."
            )
            return self.provider.generate_text(
                retry_prompt, system_prompt=PLANNER_SYSTEM)

    def run(self, user_prompt: str, project, timeline,
            style: Dict[str, Any] | None = None,
            constraints: Dict[str, Any] | None = None,
            autopilot: bool = False, max_repairs: int = 1,
            vision_provider=None, enable_vision: bool = False,
            proxy_size=(360, 640), proxy_renderer=None,
            project_path: str | None = None,
            critic_min_score: float = 6.0, frame_critic=None,
            max_rounds: int = 1, max_candidates: int = 1) -> AgentResult:
        style = dict(style or {})
        # Repair broken media and caption collisions before planning. The
        # report is explicit and is returned with the result.
        from core.agent.preflight import preflight_timeline
        timeline, preflight = preflight_timeline(
            timeline, project_path, project, drop_missing=True)
        memory = SeriesMemory.load(project_path, project)
        skill_library = (SkillLibrary.load(project_path) if project_path
                         else SkillLibrary("", {"version": 1, "skills": {},
                                                "custom": []}))
        learning = (LearningStore.load(project_path) if project_path else None)
        series_profile = (
            SeriesProfile.load(project_path) if project_path else None)
        merged_constraints = dict(constraints or {})
        blocked = list(merged_constraints.get("forbidden_terms", []))
        for term in memory.blocked_terms():
            if term not in blocked:
                blocked.append(term)
        merged_constraints["forbidden_terms"] = blocked
        ledger = ConstraintLedger.from_dict(merged_constraints)
        coverage = build_coverage(project, timeline)
        blueprint = build_blueprint(
            coverage, style, ledger.target_duration)
        audio = detect_source_audio(project, timeline)
        rhythm = build_rhythm(style, blueprint, audio)
        continuity = check_continuity(project, coverage, memory, timeline)
        context = build_context(
            project, timeline, style, ledger.as_dict(),
            coverage=coverage, blueprint=blueprint, rhythm=rhythm,
            series_memory=memory.context(), continuity=continuity)
        context["skills"] = skill_library.context()
        learning_context = learning.context() if learning else {}
        context["learning"] = (
            series_profile.merge_context(learning_context)
            if series_profile else learning_context)
        if hasattr(self.provider, "plan_edit"):
            from core.agent.visual_direction import visual_context
            try:
                context["visual"] = visual_context(timeline)
            except Exception as exc:
                context["visual"] = {"error": str(exc), "frames": []}
            try:
                from core.agent.story_graph import build_story_graph
                context["story_graph"] = build_story_graph(
                    project, timeline, context["visual"])
            except Exception as exc:
                context["story_graph"] = {"error": str(exc), "beats": []}
        session = self.session or AgentSession(project_path)
        if preflight.changed:
            session.write("preflight.json", preflight.as_dict())
        session.write("brief.json", {
            "prompt": user_prompt, "style": style,
            "constraints": ledger.as_dict(),
        })
        session.write("series_memory.json", memory.context())
        session.write("spoiler_ledger.json", {
            "blocked_terms": memory.blocked_terms(),
        })
        session.write("continuity.json", continuity)
        session.write("coverage.json", coverage)
        session.write("blueprint.json", blueprint)
        session.write("rhythm.json", rhythm)
        session.write("context.json", context)
        session.write("skills.json", skill_library.context())
        if context.get("visual"):
            session.write("visual.json", context["visual"])
        if context.get("story_graph"):
            session.write("story_graph.json", context["story_graph"])
        session.write("learning_context.json", context["learning"])
        if series_profile:
            session.write("series_profile.json", series_profile.context())
        raw = ""
        plans = []
        failures = []
        for _ in range(max(1, min(3, int(max_candidates or 1)))):
            try:
                candidate_raw = self._plan(user_prompt, context)
                plans.append(parse_plan(candidate_raw))
                raw = candidate_raw
            except (PlanError, ValueError) as exc:
                failures.append(str(exc))
        if not plans:
            return AgentResult(
                plan={}, timeline=timeline, issues=[{
                    "severity": "error", "code": "plan",
                    "message": failures[-1] if failures else "Planning failed."}],
                message="Planning failed: " + (
                    failures[-1] if failures else "unknown error"),
                session_dir=session.root, raw=raw)
        candidate_scores: List[Dict[str, Any]] = []
        chosen_index = 0
        if len(plans) > 1:
            from core.agent.preference_ranker import PreferenceRanker
            from core.agent.ranking import rank_plans
            ranker = (PreferenceRanker.load(project_path)
                      if project_path else None)
            plan, scores = rank_plans(
                plans, timeline, user_prompt, project,
                context.get("visual"), ranker=ranker)
            candidate_scores = [score.as_dict() for score in scores]
            chosen_index = next(
                (index for index, candidate in enumerate(plans)
                 if candidate is plan), 0)
            session.write("candidates.json", {
                "chosen": plan.get("summary", ""),
                "chosen_index": chosen_index,
                "scores": candidate_scores,
            })
        else:
            plan = plans[0]
        session.write("plan.json", plan)
        patch = apply_patch(
            timeline, plan.get("steps", []), continue_on_error=True)
        issues = [{
            "severity": "error", "code": "patch", "message": error}
            for error in patch.errors]
        if preflight.changed:
            issues.append({
                "severity": "warning", "code": "preflight",
                "message": "; ".join(preflight.notes[:6])})
        working = patch.timeline
        changes = list(patch.changes)
        from core.agent.quality import normalize_timeline
        quality_notes = normalize_timeline(working, project)
        if quality_notes:
            issues.append({
                "severity": "info", "code": "quality_autofix",
                "message": "; ".join(quality_notes)})
        if not any(issue.get("severity") == "error" for issue in issues):
            issues = ledger.verify(working)
        repairs = 0
        while (autopilot and repairs < max_repairs
               and any(issue.get("severity") == "error" for issue in issues)):
            repairs += 1
            repair_prompt = (
                f"Original request: {user_prompt}\n"
                f"Previous plan: {plan}\n"
                f"Verifier issues: {issues}\n"
                "Return a repair plan that fixes only these issues. "
                "Use current clip IDs from the context."
            )
            repair_context = build_context(
                project, working, style, ledger.as_dict(),
                coverage=coverage, blueprint=blueprint, rhythm=rhythm,
                series_memory=memory.context(), continuity=continuity)
            try:
                raw = self._plan(repair_prompt, repair_context)
                repair = parse_plan(raw)
            except (PlanError, ValueError) as exc:
                issues.append({
                    "severity": "error", "code": "repair",
                    "message": str(exc)})
                break
            repaired = apply_patch(
                working, repair.get("steps", []), continue_on_error=True)
            if repaired.errors:
                issues.extend({
                    "severity": "error", "code": "patch",
                    "message": error} for error in repaired.errors)
                break
            working = repaired.timeline
            changes.extend(repaired.changes)
            session.write(f"repair_{repairs}.json", repair)
            issues = ledger.verify(working)
        existing_codes = {(issue.get("code"), issue.get("message"))
                          for issue in issues}
        for issue in continuity.get("issues", []):
            key = (issue.get("code"), issue.get("message"))
            if key not in existing_codes:
                issues.append(issue)
        overlay_safety = assess_overlays(
            working,
            int(getattr(project, "settings", {}).get("width", 1080)),
            int(getattr(project, "settings", {}).get("height", 1920)))
        session.write("overlay_safety.json", overlay_safety)
        existing_codes = {(issue.get("code"), issue.get("message"))
                          for issue in issues}
        for issue in overlay_safety.get("issues", []):
            key = (issue.get("code"), issue.get("message"))
            if key not in existing_codes:
                issues.append(issue)
        critic_data = None

        def evaluate(current):
            bundle = (proxy_renderer(current) if proxy_renderer is not None
                      else render_proxy_and_frames(
                          current, width=int(proxy_size[0]),
                          height=int(proxy_size[1])))
            context = build_context(
                project, current, style, ledger.as_dict())
            context = {
                "duration": round(float(current.duration), 2),
                "clips": context["clips"],
                "style": style,
                "constraints": ledger.as_dict(),
            }
            try:
                critique = critique_frames(
                    vision_provider, bundle.frames, context)
            except Exception:
                if frame_critic is None:
                    raise
                critique = frame_critic(bundle.frames, context)
            data = {
                "scores": critique.scores,
                "weighted": critique.weighted,
                "verdict": critique.verdict,
                "issues": critique.issues,
                "suggestions": critique.suggestions,
                "backend": critique.backend,
            }
            return data, bundle

        if enable_vision and vision_provider is not None and not any(
                issue.get("severity") == "error" for issue in issues):
            bundle = None
            try:
                critic_data, bundle = evaluate(working)
                session.write("critic.json", critic_data)
                needs_revision = (
                    critic_data["verdict"] == "revise"
                    or float(critic_data["weighted"]) < float(critic_min_score))
                if needs_revision:
                    issues.extend(critic_data["issues"] or [{
                        "severity": "warning", "code": "critic",
                        "message": "Visual critic requested a revision.",
                    }])
                    if autopilot and repairs < max_repairs:
                        repairs += 1
                        critic_prompt = (
                            f"Original request: {user_prompt}\n"
                            f"Critic issues: {critic_data['issues']}\n"
                            f"Suggestions: {critic_data['suggestions']}\n"
                            f"Weighted score: {critic_data['weighted']}/10.\n"
                            "Repair only what the critic flagged."
                        )
                        repair_context = build_context(
                            project, working, style, ledger.as_dict(),
                            coverage=coverage, blueprint=blueprint,
                            rhythm=rhythm, series_memory=memory.context(),
                            continuity=continuity)
                        repair = parse_plan(self._plan(
                            critic_prompt, repair_context))
                        repaired = apply_patch(
                            working, repair.get("steps", []))
                        if repaired.ok:
                            working = repaired.timeline
                            changes.extend(repaired.changes)
                            issues = ledger.verify(working)
                            session.write(
                                f"critic_repair_{repairs}.json", repair)
                            if not any(issue.get("severity") == "error"
                                       for issue in issues):
                                before = critic_data
                                bundle.cleanup()
                                bundle = None
                                after, bundle = evaluate(working)
                                critic_data = dict(after)
                                critic_data["before"] = before
                                session.write("critic_after.json", critic_data)
                                issues = list(issues) + list(
                                    after.get("issues", []))
            except Exception as exc:
                issues.append({
                    "severity": "warning", "code": "critic_unavailable",
                    "message": f"Visual critic skipped: {exc}",
                })
            finally:
                if bundle is not None:
                    try:
                        bundle.cleanup()
                    except Exception:
                        pass
        plan_tools = [str(step.get("tool")) for step in plan.get("steps", [])]
        rounds_done = 1
        max_rounds = max(1, min(3, int(max_rounds or 1)))
        while (rounds_done < max_rounds
               and not any(issue.get("severity") == "error"
                           for issue in issues)):
            rounds_done += 1
            refinement_prompt = (
                f"Original request: {user_prompt}\n"
                f"Current cut: {working.duration:.2f}s with "
                f"{len(working.clips)} clips.\n"
                "Review the current timeline and improve it in one deliberate "
                "pass. Preserve what is already working. Avoid every pattern "
                "in learned preferences unless the explicit request asks for "
                "one of them, respect the constraints, and return "
                "only steps that make a measurable improvement. If no edit is "
                "needed, return an empty steps list."
            )
            round_context = build_context(
                project, working, style, ledger.as_dict(),
                coverage=coverage, blueprint=blueprint, rhythm=rhythm,
                series_memory=memory.context(), continuity=continuity)
            round_context["skills"] = skill_library.context()
            round_context["learning"] = (
                learning.context() if learning else {})
            try:
                raw = self._plan(refinement_prompt, round_context)
                refinement = parse_plan(raw)
            except (PlanError, ValueError) as exc:
                issues.append({
                    "severity": "warning", "code": "round",
                    "message": f"Refinement round {rounds_done} skipped: {exc}",
                })
                break
            if not refinement.get("steps"):
                session.write(f"round_{rounds_done}.json", refinement)
                break
            refined = apply_patch(
                working, refinement.get("steps", []), continue_on_error=True)
            if refined.errors:
                issues.extend({
                    "severity": "error", "code": "patch",
                    "message": error} for error in refined.errors)
                break
            working = refined.timeline
            changes.extend(refined.changes)
            plan_tools.extend(
                str(step.get("tool"))
                for step in refinement.get("steps", []))
            issues = list(ledger.verify(working))
            session.write(f"round_{rounds_done}.json", refinement)

        tools = plan_tools
        skill_ids = skill_library.skill_ids_for_tools(tools)
        run_id = ""
        learning_path = ""
        if learning is not None:
            run_id = learning.begin_run(
                request=user_prompt, summary=plan.get("summary", ""),
                style=style, tools=tools, skill_ids=skill_ids,
                changes=changes, issues=issues, critic=critic_data)
            learning_path = learning.path
            session.write("outcome.json", {
                "run_id": run_id, "tools": tools, "skill_ids": skill_ids,
                "learning_path": learning_path,
            })
        result = AgentResult(
            plan=plan, timeline=working, changes=changes, issues=issues,
            message=plan.get("message", ""),
            summary=plan.get("summary", ""), session_dir=session.root,
            raw=raw, critic=critic_data, coverage=coverage,
            blueprint=blueprint, rhythm=rhythm,
            series_memory=memory.context(), continuity=continuity,
            overlay_safety=overlay_safety,
            run_id=run_id, rounds=rounds_done,
            candidates=max(1, min(3, int(max_candidates or 1))),
            candidate_scores=candidate_scores,
            chosen_candidate=chosen_index,
            learning_path=learning_path,
            tools=tools, skill_ids=skill_ids,
            learning_context=context["learning"], style=dict(style),
            series_profile=(series_profile.context()
                            if series_profile else None),
            preflight=preflight.as_dict())
        session.write("result.json", {
            "summary": result.summary, "message": result.message,
            "changes": result.changes, "issues": result.issues,
            "critic": result.critic, "rounds": result.rounds,
        })
        return result


def repair_tool_catalog() -> str:
    return tool_catalog()
