"""Tests for the editing-skills library + auto-edit orchestrator."""
import copy
import json
import threading

import pytest

from core.agent.auto_edit import (
    analyze_timeline,
    apply_auto_edit,
    build_auto_edit_plan,
    refine_plan_with_llm,
)
from core.agent.editing_skills import (
    SKILL_PARAMETERS,
    SKILL_PLAYBOOKS,
    skill_brief,
)
from core.agent.skills import SKILLS
from core.editor.model import Timeline, TimelineClip
from core.project import Project, Segment, Visual

NARRATION = [
    "A nameless boy wakes beneath a burning sky.",
    "He remembers his mother's promise and smiles through tears.",
    "The enemy attacks and the battle for the gate begins.",
    "The secret truth is revealed: the gate knows his name.",
    "Meanwhile, across the river, the council prepares a trap.",
    "But will he open the gate, or will it consume him?",
]


def _timeline():
    timeline = Timeline()
    for index, text in enumerate(NARRATION):
        start = index * 6.0
        timeline.add(TimelineClip(
            source_path=f"panel{index}.png", start=start, duration=6.0,
            track=0, name=f"Scene {index + 1}", media_type="image",
            role="video"))
        timeline.add(TimelineClip(
            source_path=f"voice{index}.wav", start=start, duration=3.0,
            track=2, name=f"Narration {index + 1}", media_type="audio",
            role="audio", audio_bus="dialogue"))
        timeline.add(TimelineClip(
            source_path="", start=start, duration=2.8, track=3,
            name="Caption", media_type="caption", role="caption",
            text=text))
    return timeline


def _project():
    project = Project(name="t", source_type="comic", source_files=[])
    project.segments = [
        Segment(
            id=index + 1,
            visual=Visual(type="image", file=f"panel{index}.png",
                          start=0, end=6),
            narration=text)
        for index, text in enumerate(NARRATION)
    ]
    return project


def _videos(timeline):
    return sorted(
        (clip for clip in timeline.clips
         if clip.role == "video" and clip.track == 0),
        key=lambda clip: clip.start)


def test_playbooks_load_and_parameters_are_sane():
    assert set(SKILL_PLAYBOOKS) == {
        "hook_and_retention", "pacing_rhythm", "transitions_grammar",
        "audio_music_sfx", "motion_color_captions"}
    assert all(len(text) > 400 for text in SKILL_PLAYBOOKS.values())
    brief = skill_brief()
    for term in ("re-hook", "fadeblack", "duck", "42", "punch-in"):
        assert term.lower() in brief.lower()
    assert "pacing" in skill_brief(["pacing_rhythm"]).lower()
    assert skill_brief(["nope"]) == ""

    pacing = SKILL_PARAMETERS["pacing"]
    assert pacing["shot_min_s"] == 2.0
    assert pacing["shot_max_s"] == 5.0
    assert SKILL_PARAMETERS["hook"]["hook_max_s"] == 3.0
    assert SKILL_PARAMETERS["retention"]["rehook_interval_s"] == 30.0
    assert SKILL_PARAMETERS["audio"]["duck_db"] == -12.0
    assert SKILL_PARAMETERS["audio"]["duck_level"] == pytest.approx(0.25)
    assert SKILL_PARAMETERS["captions"]["max_chars"] == 42
    assert SKILL_PARAMETERS["captions"]["safe_area"] is True
    motion = SKILL_PARAMETERS["motion"]
    assert motion["punch_in_from"] == 1.0
    assert motion["punch_in_to"] == pytest.approx(1.12)
    ramp = SKILL_PARAMETERS["speed_ramp"]
    assert ramp["min"] < 1.0 < ramp["max"]
    durations = SKILL_PARAMETERS["transitions"]["durations_s"]
    assert durations["cut"] == 0.0
    assert durations["fadeblack"] > durations["flash"]


def test_new_pro_skills_registered_without_duplicates():
    ids = [skill.id for skill in SKILLS]
    assert len(ids) == len(set(ids))
    for skill_id in ("retention_rehook", "transition_grammar", "punch_in",
                     "speed_ramp", "color_pop", "cliffhanger", "jl_cuts"):
        assert skill_id in ids


def test_analyze_timeline_classifies_beats():
    beats = analyze_timeline(_timeline(), _project())
    assert [beat["beat"] for beat in beats] == [
        "hook", "setup", "escalation", "reveal", "scene_change",
        "cliffhanger"]
    assert beats[1]["emotion"] is True
    assert beats[2]["action"] is True
    assert beats[-1]["question"] is True


def test_plan_ops_cite_skills_and_transitions_are_varied():
    plan, edited = build_auto_edit_plan(_timeline(), _project())
    assert plan.ops
    known = {skill.id for skill in SKILLS}
    assert all(op.skill in known for op in plan.ops)
    assert all(op.reason for op in plan.ops)
    grouped = plan.grouped()
    for skill in ("hook", "rhythm", "jl_cuts", "transition_grammar",
                  "punch_in", "color_pop", "music", "sound_design",
                  "cliffhanger"):
        assert skill in grouped, skill
    assert "Auto edit:" in plan.summary()
    json.dumps(plan.to_dict())  # plan must stay JSON-safe

    styles = [item["style"] for item in plan.transitions]
    assert len(styles) == len(_videos(edited)) - 1
    assert len(set(styles)) >= 4  # varied, not all fade
    for previous, current in zip(styles, styles[1:]):
        assert not (previous == current and current != "cut")
    assert styles[-1] in ("fadeblack", "dipblack")
    for item in plan.transitions:
        assert item["skill"] == "transition_grammar"
        assert item["reason"]
    # Timeline clips carry the same grammar the plan records.
    clip_styles = [clip.transition_style for clip in _videos(edited)[1:]]
    assert clip_styles == styles


def test_music_ducked_and_pacing_bounds():
    plan, edited = build_auto_edit_plan(_timeline(), _project())
    music = [clip for clip in edited.clips
             if clip.role == "audio" and clip.audio_bus == "music"]
    assert len(music) == 1
    assert music[0].duck is True
    assert music[0].duck_level == pytest.approx(0.25)
    story = [clip for clip in _videos(edited) if clip.name != "Cold open"]
    assert all(2.0 <= clip.duration <= 5.0 for clip in story)
    # Reveal punch-in and color pop landed on the reveal clip.
    reveal = story[3]
    assert reveal.scale_keyframes[-1]["value"] == pytest.approx(1.12)
    assert reveal.effects["contrast"] >= 1.12
    assert reveal.effects["saturation"] >= 1.18
    # SFX hits on reveal + cliffhanger boundaries.
    hits = [clip for clip in edited.clips if clip.name == "SFX hit"]
    assert len(hits) == 2
    # Ending title because the last line asks a question.
    assert any(clip.name == "Auto cliffhanger" for clip in edited.clips)
    assert plan.score_after >= plan.score_before


def test_determinism_and_input_not_mutated():
    timeline = _timeline()
    snapshot = copy.deepcopy(timeline.to_dict())
    project = _project()
    first_plan, _ = build_auto_edit_plan(timeline, project)
    second_plan, _ = build_auto_edit_plan(timeline, project)
    assert first_plan.to_dict() == second_plan.to_dict()
    assert timeline.to_dict() == snapshot


def test_apply_writes_plan_to_project_and_reports_progress():
    project = _project()
    stages = []
    edited, plan = apply_auto_edit(
        _timeline(), project, progress=stages.append)
    assert stages[0] == "analyze"
    assert stages[-1] == "done"
    assert "transitions" in stages
    assert project.settings["auto_edit"] == plan.to_dict()
    assert project.settings["music_bed"]["path"].endswith(".mp3")
    assert edited.duration > 0


def test_cancel_raises_and_writes_nothing():
    project = _project()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        apply_auto_edit(_timeline(), project, cancel_event=cancel)
    assert "auto_edit" not in project.settings


def test_rehook_title_every_thirty_seconds():
    timeline = Timeline()
    project = Project(name="long", source_type="comic", source_files=[])
    for index in range(14):
        start = index * 6.0
        text = f"The journey continues through valley number {index}."
        timeline.add(TimelineClip(
            source_path=f"p{index}.png", start=start, duration=6.0,
            track=0, name=f"Scene {index + 1}", media_type="image",
            role="video"))
        timeline.add(TimelineClip(
            source_path=f"v{index}.wav", start=start, duration=3.0,
            track=2, media_type="audio", role="audio",
            audio_bus="dialogue"))
        project.segments.append(Segment(
            id=index + 1,
            visual=Visual(type="image", file=f"p{index}.png", start=0, end=6),
            narration=text))
    plan, edited = build_auto_edit_plan(timeline, project)
    rehooks = [clip for clip in edited.clips if clip.name == "Auto rehook"]
    assert rehooks
    assert any(op.skill == "retention_rehook" for op in plan.ops)


def test_refine_plan_with_llm_is_safe():
    plan, _ = build_auto_edit_plan(_timeline(), _project())

    class FakeProvider:
        def complete(self, prompt):
            order = list(reversed(range(len(plan.ops))))
            return json.dumps(
                {"order": order, "reasons": {"0": "Clearer reason."}})

    refined = refine_plan_with_llm(plan, FakeProvider())
    assert [op.action for op in refined.ops] == \
        [op.action for op in reversed(plan.ops)]
    assert refined.transitions == plan.transitions

    class BrokenProvider:
        def complete(self, prompt):
            raise RuntimeError("offline")

    assert refine_plan_with_llm(plan, BrokenProvider()) is plan
    assert refine_plan_with_llm(plan, None) is plan
    assert refine_plan_with_llm(plan, object()) is plan
