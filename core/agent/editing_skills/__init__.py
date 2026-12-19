"""Editing skills library: playbooks + machine-readable parameters.

The ``.md`` playbooks are the human/LLM-readable craft rules;
``SKILL_PARAMETERS`` is the same doctrine as numbers the deterministic
auto editor (``core.agent.auto_edit``) actually applies. Keep the two in
sync: if a parameter changes here, change the playbook text too.
"""
from __future__ import annotations

import os
from typing import Dict, Iterable, Optional

from core.agent.editing_skills.grammar import (
    TRANSITION_DURATIONS,
    TRANSITION_NAMES,
    choose_transition,
    normalize_transition,
)

PLAYBOOK_FILES = (
    "hook_and_retention.md",
    "pacing_rhythm.md",
    "transitions_grammar.md",
    "audio_music_sfx.md",
    "motion_color_captions.md",
)


def _load_playbooks() -> Dict[str, str]:
    folder = os.path.dirname(os.path.abspath(__file__))
    books: Dict[str, str] = {}
    for filename in PLAYBOOK_FILES:
        name = os.path.splitext(filename)[0]
        try:
            with open(os.path.join(folder, filename),
                      encoding="utf-8") as handle:
                books[name] = handle.read().strip()
        except OSError:
            books[name] = ""
    return books


SKILL_PLAYBOOKS: Dict[str, str] = _load_playbooks()

SKILL_PARAMETERS: Dict[str, dict] = {
    "hook": {
        "hook_max_s": 3.0,
        "hook_target_s": 2.2,
        "cold_open_s": 1.25,
        "hook_title_delay_s": 0.25,
        "hook_title_hold_s": 2.2,
    },
    "retention": {
        "rehook_interval_s": 30.0,
        "rehook_hold_s": 1.8,
        "rehook_min_gap_from_end_s": 3.0,
    },
    "pacing": {
        "shot_min_s": 2.0,
        "shot_max_s": 5.0,
        "targets_s": {
            "hook": 2.2,
            "setup": 3.2,
            "same_scene": 2.8,
            "escalation": 2.4,
            "reveal": 3.6,
            "scene_change": 3.0,
            "cliffhanger": 3.4,
        },
        "variation_cycle_s": (0.0, 0.2, 0.4),
    },
    "audio": {
        "j_cut_lead_s": 0.10,
        "l_cut_tail_s": 0.12,
        "voice_fade_s": 0.08,
        "music_volume": 0.10,
        "duck_db": -12.0,
        # 10^(-12/20) = 0.251; the studio standard rounds to 0.25.
        "duck_level": 0.25,
        "sfx_volume": 0.45,
        "sfx_max_s": 1.6,
    },
    "captions": {
        "max_chars": 42,
        "safe_area": True,
        "ending_title_hold_s": 1.6,
    },
    "transitions": {
        "names": TRANSITION_NAMES,
        "durations_s": dict(TRANSITION_DURATIONS),
        "first_boundary_s": 0.16,
        "max_s": 0.5,
    },
    "motion": {
        "punch_in_from": 1.0,
        "punch_in_to": 1.12,
        "slow_push_to": 1.05,
        "pan_base_scale": 1.08,
        "pan_px": 14.0,
        "drift_px": 10.0,
    },
    "color": {
        "contrast": 1.08,
        "saturation": 1.12,
        "brightness": 0.02,
        "reveal_contrast": 1.12,
        "reveal_saturation": 1.18,
    },
    "speed_ramp": {
        "min": 0.5,
        "max": 2.0,
        "action_min": 1.10,
        "action_max": 1.25,
        "slowmo_min": 0.5,
        "slowmo_max": 0.75,
    },
}


def skill_brief(names: Optional[Iterable[str]] = None) -> str:
    """Playbooks combined into one LLM-ready brief.

    ``names`` optionally selects a subset (e.g. ``["pacing_rhythm"]``);
    unknown names are ignored. With no argument every playbook is included
    in library order.
    """
    if names is None:
        selected = [name for name in SKILL_PLAYBOOKS if SKILL_PLAYBOOKS[name]]
    else:
        selected = [name for name in names if SKILL_PLAYBOOKS.get(name)]
    return "\n\n".join(SKILL_PLAYBOOKS[name] for name in selected)


__all__ = [
    "PLAYBOOK_FILES",
    "SKILL_PARAMETERS",
    "SKILL_PLAYBOOKS",
    "TRANSITION_DURATIONS",
    "TRANSITION_NAMES",
    "choose_transition",
    "normalize_transition",
    "skill_brief",
]
