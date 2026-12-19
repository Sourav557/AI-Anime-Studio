"""Weighted professional editing skills with project-local learning.

The library is intentionally data-driven: every skill has stable id, craft
category, instruction and the timeline tools that exercise it.  Accepted and
rejected edits adjust weights, so the same planner receives a different brief
as the editor learns a project's taste.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Tuple

from core.agent.statefile import locked_state, write_json_atomic


@dataclass(frozen=True)
class EditingSkill:
    id: str
    category: str
    instruction: str
    tools: Tuple[str, ...]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "instruction": self.instruction,
            "tools": list(self.tools),
        }


SKILLS: Tuple[EditingSkill, ...] = (
    EditingSkill(
        "hook", "Story",
        "HOOK: earn attention in the first 1-3 seconds with a strong image, "
        "motion or line; never open on a slow title card.",
        ("trim_clip", "add_title", "select_cutaway", "split_clip")),
    EditingSkill(
        "story", "Story",
        "STORY: every cut advances goal, obstacle, consequence or revelation. "
        "Cut exposition, keep reactions, end beats on forward motion.",
        ("delete_clip", "delete_beat", "move_clip", "trim_clip",
         "select_cutaway")),
    EditingSkill(
        "rhythm", "Rhythm",
        "RHYTHM: vary shot length; use short bursts for escalation and longer "
        "holds for emotion. Do not cut on every beat.",
        ("trim_clip", "set_speed", "beat_sync")),
    EditingSkill(
        "continuity", "Continuity",
        "CONTINUITY: respect the 180-degree line, 30-degree rule, eye trace, "
        "screen direction and match cuts on action.",
        ("move_clip", "split_clip", "match_cut")),
    EditingSkill(
        "audio", "Audio",
        "AUDIO: use J-cuts and L-cuts to lead or trail sound across picture; "
        "duck music under narration; keep room tone continuous; trim silence.",
        ("set_volume", "set_jl_cut", "set_bus", "trim_silence",
         "mute_fillers")),
    EditingSkill(
        "coverage", "Coverage",
        "COVERAGE: insert B-roll, reaction shots and subject reframes when the "
        "main shot runs out of visual information.",
        ("insert_broll", "select_cutaway", "reframe_subject")),
    EditingSkill(
        "music", "Music",
        "MUSIC: choose a licensed music bed and cut picture on a musical beat "
        "grid when the scene calls for rhythm.",
        ("select_music", "auto_music", "beat_sync")),
    EditingSkill(
        "finishing", "Finishing",
        "FINISHING: use colour grading, keyframes, multicam angle cuts and "
        "delivery settings only when they serve the story.",
        ("apply_effect", "set_color_grade", "set_keyframes")),
    EditingSkill(
        "captions", "Captions",
        "CAPTIONS: keep text inside safe areas, one idea per line, high "
        "contrast, and never cover faces or source text.",
        ("add_caption", "add_title")),
    EditingSkill(
        "transitions", "Transitions",
        "TRANSITIONS: hard cuts by default; use fades, wipes or speed ramps "
        "only when they serve a story beat.",
        ("set_transition",)),
    EditingSkill(
        "cuts", "Cutting",
        "CUTS: use jump cuts to remove dead time, match cuts to connect shapes "
        "or actions, and cutaways to cover edits without breaking continuity.",
        ("split_clip", "delete_clip", "trim_clip")),
    EditingSkill(
        "montage", "Montage",
        "MONTAGE: compress time with a rhythm of wide, detail and reaction "
        "shots; never montage two shots that occupy the same story beat.",
        ("build_montage", "move_clip")),
    EditingSkill(
        "sound_design", "Sound",
        "SOUND DESIGN: separate dialogue, music, ambience and effects; add "
        "Foley and whooshes only at physical actions or transitions.",
        ("auto_sfx",)),
    EditingSkill(
        "mix", "Audio",
        "MIX: level dialogue first, duck music under speech, keep peaks below "
        "clipping, and preserve meaningful pauses.",
        ("set_volume", "set_bus", "trim_silence")),
    EditingSkill(
        "color", "Color",
        "COLOR: correct exposure and white balance before grading; keep skin "
        "tones consistent and use a restrained palette per act.",
        ("set_color_grade", "apply_effect")),
    EditingSkill(
        "motion", "Motion",
        "MOTION: animate stills with slow zoom, directional pan or parallax; "
        "avoid fast moves that expose low-resolution art.",
        ("set_keyframes", "reframe_subject", "reframe_face")),
    EditingSkill(
        "multicam", "Multicam",
        "MULTICAM: sync by audio waveform, cut to the active speaker, and hold "
        "a wide shot when speakers overlap.",
        ("multicam_cut",)),
    EditingSkill(
        "accessibility", "Accessibility",
        "ACCESSIBILITY: keep captions inside safe areas, high contrast, one "
        "idea per line, and never cover faces or source lettering.",
        ("add_caption",)),
    EditingSkill(
        "organization", "Organization",
        "ORGANIZATION: name clips, separate selects, keep proxies, and remove "
        "unused media before delivery.",
        ("export_decision",)),
    EditingSkill(
        "delivery", "Delivery",
        "DELIVERY: match resolution, frame rate, aspect ratio and loudness to "
        "the platform; verify the final file after export.",
        ("export_decision",)),
    EditingSkill(
        "finish", "Finishing",
        "FINISH: add a restrained hook title, close dead air, normalize "
        "loudness and deliver a clean final frame.",
        ("add_title", "trim_silence", "set_volume")),
    EditingSkill(
        "silence", "Audio",
        "SILENCE: remove dead air and filler words, but preserve intentional "
        "pauses that carry emotion or comic timing.",
        ("trim_silence", "auto_trim_silence", "mute_silences",
         "mute_fillers")),
    EditingSkill(
        "reframe", "Reframing",
        "REFRAME: keep the subject's eyes on the upper third, protect gestures "
        "and source text, and use one deliberate push-in per beat.",
        ("reframe_subject", "reframe_face")),
    EditingSkill(
        "speed", "Rhythm",
        "SPEED: change clip speed only to compress travel, time or repeated "
        "action; keep speech natural and never rush an emotional beat.",
        ("set_speed",)),
    EditingSkill(
        "titles", "Titles",
        "TITLES: use one clear title per idea, keep it inside safe areas and "
        "remove it before it competes with the next beat.",
        ("add_title",)),
    EditingSkill(
        "broll", "Coverage",
        "B-ROLL: cover cuts and flat narration with relevant inserts, "
        "reaction shots or environmental detail; never repeat the same shot.",
        ("insert_broll", "select_cutaway", "match_cut")),
    EditingSkill(
        "beat_sync", "Music",
        "BEAT SYNC: detect the real music beats and align only major cuts; "
        "leave breathing room between cuts and skip weak beats.",
        ("detect_beats", "beat_sync", "select_music")),
    EditingSkill(
        "retention_rehook", "Story",
        "RETENTION REHOOK: every ~30 seconds restate the stakes or open a "
        "new question with a short safe-area title (~1.8s, max 42 chars) at "
        "a scene change or escalation; never repeat the same wording.",
        ("add_title", "add_caption")),
    EditingSkill(
        "transition_grammar", "Transitions",
        "TRANSITION GRAMMAR: style says what kind of join this is - cut "
        "inside a scene, dissolve/wipe for scene changes, whip/slide for "
        "escalation, flash/zoomin for reveals, fadeblack into the final "
        "cliffhanger; never repeat a non-cut style on adjacent boundaries.",
        ("set_transition",)),
    EditingSkill(
        "punch_in", "Motion",
        "PUNCH-IN: on reveals and the cliffhanger, push scale 1.00 to 1.12 "
        "across the shot; one punch-in per beat, emotion beats get a slow "
        "1.00 to 1.05 push instead.",
        ("set_keyframes", "reframe_subject")),
    EditingSkill(
        "speed_ramp", "Rhythm",
        "SPEED RAMP: picture only, 0.5x to 2.0x; action emphasis "
        "1.10-1.25x, impact slow-motion 0.5-0.75x, speech always 1.0x.",
        ("set_speed", "trim_clip")),
    EditingSkill(
        "color_pop", "Color",
        "COLOR POP: panels get contrast ~1.08 and saturation ~1.12 "
        "(reveals 1.12/1.18), inside delivery clamps; never flatten a "
        "deliberate existing grade.",
        ("set_color_grade", "apply_effect")),
    EditingSkill(
        "cliffhanger", "Story",
        "CLIFFHANGER: frame the final beat as unresolved - longer hold "
        "(~3.4s), fadeblack into it, last line ends on a question or "
        "threat, ending title when narration asks a question.",
        ("add_title", "set_transition", "trim_clip")),
    EditingSkill(
        "jl_cuts", "Audio",
        "J/L CUTS: narration leads picture by ~0.10s (J-cut) and may ring "
        "~0.12s past it (L-cut); no silence holes between lines, duck "
        "music -12 dB (duck_level 0.25) under speech.",
        ("set_jl_cut", "set_volume", "set_bus")),
)

EDITING_SKILLS = tuple(skill.instruction for skill in SKILLS)
MIN_WEIGHT = 0.35
MAX_WEIGHT = 2.0
DEFAULT_WEIGHT = 1.0


def skill_brief() -> str:
    """All built-in craft rules, used as the planner's standing doctrine."""
    return "\n".join(f"- {line}" for line in EDITING_SKILLS)


def default_skill_path(project_path: str | None) -> str:
    if project_path:
        base = os.path.dirname(os.path.abspath(project_path))
        stem = os.path.splitext(os.path.basename(project_path))[0]
        name = (stem.replace(os.sep, "_").strip()[:80] or "project")
        filename = f"{name}.editor_skills.json"
    else:
        base = os.path.expanduser("~")
        filename = "editor_skills.json"
    return os.path.join(base, ".anime_ai_studio", filename)


class SkillLibrary:
    """Persistent per-project skill weights and custom craft rules."""

    def __init__(self, path: str, data: Dict[str, Any] | None = None):
        self.path = path
        if data is None and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = None
        self.data = data or {"version": 1, "skills": {}, "custom": []}

    @classmethod
    def load(cls, project_path: str | None) -> "SkillLibrary":
        path = default_skill_path(project_path)
        data: Dict[str, Any] = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("version", 1)
        data.setdefault("skills", {})
        data.setdefault("custom", [])
        return cls(path=path, data=data)

    @staticmethod
    def _read(path: str) -> Dict[str, Any] | None:
        if not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                value = json.load(handle)
            return value if isinstance(value, dict) else None
        except (OSError, ValueError):
            return None

    def _merge(self, current: Dict[str, Any] | None) -> None:
        if not current:
            return
        local = self.data.setdefault("skills", {})
        for skill_id, external in (current.get("skills") or {}).items():
            if not isinstance(external, dict):
                continue
            existing = local.get(skill_id)
            if not isinstance(existing, dict):
                local[skill_id] = dict(external)
                continue
            local_total = (int(existing.get("accepted", 0))
                           + int(existing.get("rejected", 0)))
            ext_total = (int(external.get("accepted", 0))
                         + int(external.get("rejected", 0)))
            if ext_total > local_total:
                local[skill_id] = dict(external)
        custom = self.data.setdefault("custom", [])
        known = {item.get("id") for item in custom if isinstance(item, dict)}
        for item in current.get("custom", []):
            if isinstance(item, dict) and item.get("id") not in known:
                custom.append(item)

    def save(self, merge: bool = True) -> None:
        with locked_state(self.path):
            if merge:
                self._merge(self._read(self.path))
            write_json_atomic(self.path, self.data)

    def custom_skills(self) -> List[EditingSkill]:
        result = []
        for item in self.data.get("custom", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            result.append(EditingSkill(
                str(item["id"]), str(item.get("category", "Custom")),
                str(item.get("instruction", "")),
                tuple(str(tool) for tool in item.get("tools", []))))
        return result

    def all_skills(self) -> List[EditingSkill]:
        return list(SKILLS) + self.custom_skills()

    def _stat(self, skill_id: str) -> Dict[str, Any]:
        stats = self.data.setdefault("skills", {})
        return stats.setdefault(skill_id, {
            "weight": DEFAULT_WEIGHT, "accepted": 0, "rejected": 0})

    def _resolve(self, skill_id: str) -> str:
        wanted = str(skill_id).strip().lower()
        for skill in self.all_skills():
            if skill.id.lower() == wanted:
                return skill.id
        return ""

    def weight(self, skill_id: str) -> float:
        resolved = self._resolve(skill_id)
        if not resolved:
            return 0.0
        return float(self._stat(resolved).get("weight", DEFAULT_WEIGHT))

    def context(self, limit: int = 12) -> Dict[str, Any]:
        ranked = sorted(
            self.all_skills(),
            key=lambda skill: (-self.weight(skill.id),
                               EDITING_SKILLS.index(skill.instruction)
                               if skill.instruction in EDITING_SKILLS else 999))
        return {
            "top": [
                {
                    "id": skill.id,
                    "category": skill.category,
                    "weight": round(self.weight(skill.id), 3),
                    "accepted": int(self._stat(skill.id).get("accepted", 0)),
                    "rejected": int(self._stat(skill.id).get("rejected", 0)),
                    "instruction": skill.instruction,
                }
                for skill in ranked[:limit]
            ],
            "custom_count": len(self.custom_skills()),
        }

    def scored_brief(self, limit: int = 12) -> str:
        ranked = sorted(
            self.all_skills(), key=lambda skill: -self.weight(skill.id))
        lines = []
        for skill in ranked[:limit]:
            weight = self.weight(skill.id)
            lines.append(f"- [{weight:.2f}] {skill.instruction}")
        return "\n".join(lines)

    def skill_ids_for_tools(self, tool_names: Iterable[str]) -> List[str]:
        used = {str(tool) for tool in tool_names}
        return [skill.id for skill in self.all_skills()
                if used.intersection(skill.tools)]

    def record(self, tool_names: Iterable[str], accepted: bool,
               amount: float = 0.12) -> List[str]:
        """Credit or penalize every skill exercised by a plan's tools."""
        touched = []
        for skill in self.all_skills():
            if not {str(tool) for tool in tool_names}.intersection(skill.tools):
                continue
            stat = self._stat(skill.id)
            delta = abs(float(amount)) * (1 if accepted else -1)
            stat["weight"] = round(max(
                MIN_WEIGHT, min(MAX_WEIGHT,
                                float(stat.get("weight", DEFAULT_WEIGHT))
                                + delta)), 4)
            key = "accepted" if accepted else "rejected"
            stat[key] = int(stat.get(key, 0)) + 1
            touched.append(skill.id)
        if touched:
            self.save()
        return touched

    def set_weight(self, skill_id: str, weight: float) -> float:
        resolved = self._resolve(skill_id)
        if not resolved:
            raise KeyError(f"Unknown skill: {skill_id}")
        clamped = round(max(MIN_WEIGHT, min(MAX_WEIGHT, float(weight))), 4)
        self._stat(resolved)["weight"] = clamped
        self.save()
        return clamped

    def add_custom(self, skill_id: str, instruction: str,
                   tools: Iterable[str], category: str = "Custom") -> EditingSkill:
        tool_list = [str(tool) for tool in tools]
        clean = re.sub(r"[^a-z0-9_-]+", "-", skill_id.lower()).strip("-")[:64]
        if not clean:
            raise ValueError("Skill id must contain letters or digits.")
        if not instruction.strip():
            raise ValueError("Skill instruction cannot be empty.")
        if not tool_list:
            raise ValueError("A custom skill needs at least one timeline tool.")
        from core.agent.tools import TOOL_NAMES
        unknown = [tool for tool in tool_list if tool not in TOOL_NAMES]
        if unknown:
            raise ValueError("Unknown timeline tool(s): " + ", ".join(unknown))
        if clean in {skill.id for skill in self.all_skills()}:
            raise ValueError(f"Skill id already exists: {clean}")
        item = {
            "id": clean, "category": category,
            "instruction": instruction.strip()[:1200],
            "tools": tool_list,
        }
        self.data.setdefault("custom", []).append(item)
        self._stat(clean)
        self.save()
        return EditingSkill(clean, category, item["instruction"],
                            tuple(item["tools"]))

    def reset(self) -> None:
        self.data["skills"] = {}
        self.save(merge=False)
