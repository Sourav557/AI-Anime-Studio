"""Transition grammar shared by autopilot and the auto-edit orchestrator.

Contract with the render layer: ``core/render/transitions.py`` may provide
``TRANSITIONS``, ``normalize_transition(name)`` and
``choose_transition(context) -> (name, duration, reason)`` where context
keys are ``beat``, ``index``, ``total``, ``previous`` and ``narration``.
``index`` is the 0-based boundary index (between clip ``index`` and
``index + 1``), ``total`` is the clip count, and ``previous`` is the
previous boundary's style name ("" if none). When the render module is
present its durations win; the local table below is the offline fallback.

This module prefers that implementation when it exists and falls back to
the deterministic grammar in ``transitions_grammar.md`` when it does not,
so the agent layer never hard-depends on the render layer.
"""
from __future__ import annotations

from typing import Dict, Tuple

TRANSITION_NAMES = (
    "cut", "dissolve", "fadeblack", "dipblack", "flash",
    "slideleft", "slideright", "slideup", "slidedown",
    "wipeleft", "wiperight", "zoomin", "whip",
)

TRANSITION_DURATIONS: Dict[str, float] = {
    "cut": 0.0,
    "dissolve": 0.30,
    "fadeblack": 0.45,
    "dipblack": 0.40,
    "flash": 0.18,
    "slideleft": 0.28,
    "slideright": 0.28,
    "slideup": 0.28,
    "slidedown": 0.28,
    "wipeleft": 0.30,
    "wiperight": 0.30,
    "zoomin": 0.35,
    "whip": 0.22,
}

_ALIASES = {
    "fade": "dissolve",
    "crossfade": "dissolve",
    "fade_to_black": "fadeblack",
    "dip_to_black": "dipblack",
    "hard_cut": "cut",
    "none": "cut",
    "zoom": "zoomin",
    "whip_pan": "whip",
}

# Beat -> ((style, duration), (alternate style, duration)). Alternating by
# boundary parity keeps repeated beats from repeating the same join.
_BEAT_STYLES: Dict[str, Tuple[Tuple[str, float], Tuple[str, float]]] = {
    "hook": (("zoomin", 0.30), ("flash", 0.18)),
    "setup": (("dissolve", 0.30), ("wipeleft", 0.28)),
    "same_scene": (("cut", 0.0), ("cut", 0.0)),
    "escalation": (("whip", 0.22), ("slideleft", 0.28)),
    "reveal": (("flash", 0.18), ("zoomin", 0.35)),
    "scene_change": (("dissolve", 0.35), ("wipeleft", 0.30)),
    "cliffhanger": (("fadeblack", 0.45), ("dipblack", 0.40)),
}

_REVEAL_WORDS = ("suddenly", "secret", "truth", "revealed", "turns out")


def normalize_transition(name: str) -> str:
    """Canonical transition name; unknown names degrade to dissolve."""
    clean = str(name or "").strip().lower().replace("-", "").replace(" ", "")
    if clean in TRANSITION_NAMES:
        return clean
    squashed = str(name or "").strip().lower()
    if squashed in _ALIASES:
        return _ALIASES[squashed]
    return "dissolve"


def _fallback_choose(context: dict) -> Tuple[str, float, str]:
    beat = str(context.get("beat") or "setup").strip().lower()
    index = int(context.get("index") or 0)
    total = int(context.get("total") or 0)
    previous = normalize_transition(context.get("previous") or "") \
        if context.get("previous") else ""
    narration = str(context.get("narration") or "").lower()

    if beat not in _BEAT_STYLES:
        beat = "setup"
    if beat == "same_scene" and any(word in narration
                                    for word in _REVEAL_WORDS):
        beat = "reveal"

    # The first story boundary keeps the legacy 0.16s short dissolve so
    # existing timelines/tests that pin that duration stay valid, unless
    # the beat itself demands a stronger join.
    if index <= 0 and beat in ("setup", "same_scene"):
        style, duration = "dissolve", 0.16
        reason = "short dissolve into the story after the hook"
    else:
        primary, alternate = _BEAT_STYLES[beat]
        style, duration = primary if index % 2 == 0 else alternate
        reason = f"{beat} beat join"
        if total > 1 and index >= total - 2 and beat == "cliffhanger":
            style, duration = "fadeblack", TRANSITION_DURATIONS["fadeblack"]
            reason = "fade to black into the cliffhanger ending"

    # Never repeat the same non-cut style on adjacent boundaries.
    if previous and style == previous and style != "cut":
        primary, alternate = _BEAT_STYLES[beat]
        for candidate, cand_duration in (alternate, primary):
            if candidate != previous:
                style, duration = candidate, cand_duration
                reason += "; rotated to avoid repeating the previous join"
                break
    return style, round(float(duration), 3), reason


def choose_transition(context: dict,
                      prefer_render: bool = True) -> Tuple[str, float, str]:
    """Pick (style, duration, reason) for one boundary.

    Prefers ``core.render.transitions.choose_transition`` when that module
    exists; any import or runtime failure falls back to the local grammar.
    ``prefer_render=False`` forces the local grammar (the legacy
    ``autopilot.set_cut_style`` filler uses it so its first-boundary
    0.16s duration stays backward compatible). A cliffhanger final
    boundary is always fadeblack/dipblack and adjacent non-cut styles
    never repeat, whichever layer answered.
    """
    context = dict(context or {})
    beat = str(context.get("beat") or "").strip().lower()
    index = int(context.get("index") or 0)
    total = int(context.get("total") or 0)
    previous = str(context.get("previous") or "")

    style = duration = reason = None
    if prefer_render:
        try:
            from core.render.transitions import (
                choose_transition as render_choose)
            picked = render_choose(context)
            style = normalize_transition(picked[0])
            duration, reason = float(picked[1]), str(picked[2])
        except Exception:
            style = None
    if style is None:
        style, duration, reason = _fallback_choose(context)

    if beat == "cliffhanger" and total > 1 and index >= total - 2:
        if style not in ("fadeblack", "dipblack"):
            style = "fadeblack"
            duration = TRANSITION_DURATIONS["fadeblack"]
            reason = (reason + "; " if reason else "") + \
                "final boundary fades to black for the cliffhanger"
    if previous and style == normalize_transition(previous) \
            and style != "cut":
        alt_style, alt_duration, _ = _fallback_choose(
            {**context, "index": index + 1})
        if alt_style != style and alt_style != "cut":
            style, duration = alt_style, alt_duration
            reason = (reason + "; " if reason else "") + \
                "rotated to avoid repeating the previous join"
    if style == "cut":
        duration = 0.0
    return style, round(max(0.0, float(duration)), 3), reason or f"{beat} join"
