"""Transition registry, story grammar, and FFmpeg xfade chain builder.

This module is the single source of truth for edit transitions shared by
the Assemble timeline renderer (``core.editor.render``) and the comic
recap renderer (``core.render.long_video``).

Canonical names are story-level ("dissolve", "flash", "whip"); each maps
to one FFmpeg ``xfade`` transition name.  ``cut`` has no xfade name and
is rendered as a plain concat join.

Grammar (``choose_transition``) is deterministic: the same context always
yields the same choice, so auto-edit plans are reproducible and testable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class TransitionSpec:
    """One canonical transition."""

    name: str
    xfade: Optional[str]          # FFmpeg xfade name; None for a hard cut
    default_duration: float        # seconds
    description: str
    story_use: str


def _spec(name, xfade, duration, description, story_use):
    return TransitionSpec(name, xfade, duration, description, story_use)


TRANSITIONS: Dict[str, TransitionSpec] = {
    spec.name: spec
    for spec in [
        _spec("cut", None, 0.0,
              "Hard cut, no blend.",
              "Same scene, action beats, dialogue rhythm."),
        _spec("dissolve", "fade", 0.4,
              "Cross-dissolve between shots.",
              "Time passing, emotion, gentle scene change."),
        _spec("fadeblack", "fadeblack", 0.6,
              "Fade out to black and back in.",
              "Chapter end, cliffhanger, heavy beat."),
        _spec("dipblack", "fadeblack", 0.9,
              "Longer dip to black than fadeblack.",
              "Major time skip, act break, sombre turn."),
        _spec("flash", "fadewhite", 0.25,
              "Short flash through white.",
              "Reveal, impact, power awakening, memory hit."),
        _spec("slideleft", "slideleft", 0.35,
              "Incoming shot slides in moving left.",
              "Meanwhile / elsewhere, following movement."),
        _spec("slideright", "slideright", 0.35,
              "Incoming shot slides in moving right.",
              "Meanwhile / elsewhere, reverse movement."),
        _spec("slideup", "slideup", 0.35,
              "Incoming shot slides in moving up.",
              "Rising tension, looking up, new floor/level."),
        _spec("slidedown", "slidedown", 0.35,
              "Incoming shot slides in moving down.",
              "Falling, descending, returning to ground level."),
        _spec("wipeleft", "wipeleft", 0.4,
              "Wipe revealing the next shot leftwards.",
              "Scene change with momentum, montage."),
        _spec("wiperight", "wiperight", 0.4,
              "Wipe revealing the next shot rightwards.",
              "Scene change with momentum, montage."),
        _spec("wipeup", "wipeup", 0.4,
              "Wipe revealing the next shot upwards.",
              "Scene change, rising reveal."),
        _spec("wipedown", "wipedown", 0.4,
              "Wipe revealing the next shot downwards.",
              "Scene change, dropping into a new place."),
        _spec("zoomin", "zoomin", 0.35,
              "Punch-in zoom into the next shot.",
              "Hook, reveal, realisation, emphasis."),
        _spec("whip", "smoothleft", 0.22,
              "Fast whip-pan style slide.",
              "Battle, chase, sudden action turn."),
        _spec("circleopen", "circleopen", 0.5,
              "Circular iris opening into the next shot.",
              "Dream, flashback entry, focus pull to a face."),
    ]
}

_ALIASES: Dict[str, str] = {
    "crossfade": "dissolve",
    "cross-fade": "dissolve",
    "fade": "dissolve",
    "dissolve": "dissolve",
    "punch": "zoomin",
    "punch-in": "zoomin",
    "zoom": "zoomin",
    "zoom-in": "zoomin",
    "whip-pan": "whip",
    "whippan": "whip",
    "smoothleft": "whip",
    "dip-to-black": "dipblack",
    "dip-black": "dipblack",
    "fade-to-black": "fadeblack",
    "fade-black": "fadeblack",
    "fadeblack": "fadeblack",
    "impact": "flash",
    "fadewhite": "flash",
    "fade-white": "flash",
    "flash-white": "flash",
    "hard-cut": "cut",
    "hardcut": "cut",
    "none": "cut",
    "circle-open": "circleopen",
    "iris": "circleopen",
}
# Directional names also accept hyphenated / spaced spellings.
for _name in list(TRANSITIONS):
    for _prefix in ("slide", "wipe"):
        if _name.startswith(_prefix):
            _ALIASES[f"{_prefix}-{_name[len(_prefix):]}"] = _name


def _key(name) -> str:
    text = str(name or "").strip().lower()
    text = re.sub(r"[\s_]+", "-", text)
    return text.strip("-")


def normalize_transition(name) -> str:
    """Return the canonical transition name for ``name``.

    Aliases (``crossfade``/``fade`` -> ``dissolve``, ``punch`` ->
    ``zoomin``, ``whip-pan`` -> ``whip``, ``dip-to-black`` ->
    ``dipblack``, ``impact`` -> ``flash`` ...) resolve to their
    canonical name.  Anything unknown falls back to ``dissolve`` so a
    stray style string can never produce an invalid xfade graph.
    """
    key = _key(name)
    if key in TRANSITIONS:
        return key
    if key in _ALIASES:
        return _ALIASES[key]
    squashed = key.replace("-", "")
    if squashed in TRANSITIONS:
        return squashed
    return "dissolve"


# ---------------------------------------------------------------------------
# Story grammar
# ---------------------------------------------------------------------------

_REVEAL_WORDS = ("reveal", "revealed", "reveals", "secret", "secrets",
                 "suddenly", "truth", "awakens", "awakened")
_MEANWHILE_WORDS = ("meanwhile", "elsewhere", "back at", "across town",
                    "at the same time", "in another")
_BATTLE_WORDS = ("battle", "fight", "fights", "fighting", "attack",
                 "attacks", "clash", "war", "combat", "duel")
_CLIFFHANGER_WORDS = ("cliffhanger", "to be continued")

# When the grammar pick would repeat the previous transition, swap to
# this partner instead (cuts are exempt: they may repeat freely).
_ALTERNATE = {
    "dissolve": "cut",
    "fadeblack": "dipblack",
    "dipblack": "fadeblack",
    "flash": "zoomin",
    "zoomin": "flash",
    "whip": "cut",
    "slideleft": "slideright",
    "slideright": "slideleft",
    "slideup": "slidedown",
    "slidedown": "slideup",
    "wipeleft": "wiperight",
    "wiperight": "wipeleft",
    "wipeup": "wipedown",
    "wipedown": "wipeup",
    "circleopen": "dissolve",
}


def _contains(text: str, words: Iterable[str]) -> Optional[str]:
    for word in words:
        if re.search(r"\b" + re.escape(word) + r"\b", text):
            return word
    return None


def choose_transition(context: Optional[dict] = None) -> Tuple[str, float, str]:
    """Pick a transition for one boundary from story context.

    ``context`` keys (all optional):
      ``beat``      hook | setup | escalation | reveal | cliffhanger |
                    scene_change | same_scene | action | emotion
      ``index``     0-based boundary index (between clip index and
                    index + 1)
      ``total``     total number of clips/segments
      ``previous``  canonical (or alias) name used at the last boundary
      ``narration`` narration text for the incoming segment; keywords
                    can override the beat

    Returns ``(name, duration, reason)``.  Rules, in priority order:
    cliffhanger/final -> fadeblack; reveal/secret/suddenly keywords ->
    flash/zoomin; meanwhile/elsewhere -> slide (direction by index
    parity); battle/fight -> whip/cut; otherwise the beat table.
    Same-scene boundaries alternate cut / short dissolve.  A non-cut
    transition never repeats the previous boundary's transition.
    """
    context = dict(context or {})
    beat = _key(context.get("beat") or "").replace("-", "_")
    try:
        index = max(0, int(context.get("index", 0) or 0))
    except (TypeError, ValueError):
        index = 0
    try:
        total = max(0, int(context.get("total", 0) or 0))
    except (TypeError, ValueError):
        total = 0
    previous = (normalize_transition(context.get("previous"))
                if context.get("previous") else None)
    narration = str(context.get("narration")
                    or context.get("narration_text")
                    or context.get("text") or "").lower()
    is_last = total > 1 and index >= total - 2
    even = index % 2 == 0

    name: Optional[str] = None
    duration: Optional[float] = None
    reason = ""

    cliff_word = _contains(narration, _CLIFFHANGER_WORDS)
    if beat == "cliffhanger" or cliff_word or (
            is_last and _contains(narration, ("final", "finally"))):
        name, duration = "fadeblack", 0.7
        reason = "cliffhanger/final beat fades to black"
    elif beat == "reveal" or _contains(narration, _REVEAL_WORDS):
        name = "flash" if even else "zoomin"
        word = _contains(narration, _REVEAL_WORDS)
        reason = (f"reveal keyword '{word}' punches in" if word
                  else "reveal beat punches in")
    elif _contains(narration, _MEANWHILE_WORDS):
        name = "slideleft" if even else "slideright"
        reason = "meanwhile/elsewhere slides to the parallel scene"
    elif beat == "action" or _contains(narration, _BATTLE_WORDS):
        name = "whip" if even else "cut"
        word = _contains(narration, _BATTLE_WORDS)
        reason = (f"battle keyword '{word}' whips/cuts for pace" if word
                  else "action beat whips/cuts for pace")
    elif beat == "hook":
        name, duration = "zoomin", 0.3
        reason = "hook punches in to grab attention"
    elif beat == "setup":
        name = "dissolve"
        reason = "setup dissolves gently into the story"
    elif beat == "escalation":
        name = "slideleft" if even else "slideright"
        duration = 0.3
        reason = "escalation slides with rising momentum"
    elif beat == "scene_change":
        name = "wipeleft" if even else "wiperight"
        reason = "scene change wipes to the new location"
    elif beat == "emotion":
        name, duration = "dissolve", 0.6
        reason = "emotion beat lingers on a slow dissolve"
    elif beat == "same_scene" or context.get("same_scene"):
        if even:
            name, duration = "cut", 0.0
            reason = "same scene hard-cuts to keep rhythm"
        else:
            name, duration = "dissolve", 0.25
            reason = "same scene short dissolve to soften the cut"
    else:
        # No usable beat: alternate cut / short dissolve like same-scene
        # so an unlabelled recap still breathes without showing off.
        if even:
            name, duration = "cut", 0.0
            reason = "unlabelled boundary defaults to a cut"
        else:
            name, duration = "dissolve", 0.25
            reason = "unlabelled boundary defaults to a short dissolve"

    if previous and name != "cut" and name == previous:
        swapped = _ALTERNATE.get(name, "cut")
        reason += f"; swapped {name}->{swapped} to avoid repeating previous"
        name = swapped
        duration = None  # use the swapped transition's default

    if duration is None:
        duration = TRANSITIONS[name].default_duration
    if name == "cut":
        duration = 0.0
    return name, float(duration), reason


# ---------------------------------------------------------------------------
# FFmpeg chain builders
# ---------------------------------------------------------------------------

def _entry_parts(entry) -> Tuple[str, Optional[float]]:
    """Normalise one transition entry to (canonical name, duration|None)."""
    if entry is None:
        return "cut", 0.0
    if isinstance(entry, str):
        return normalize_transition(entry), None
    if isinstance(entry, (tuple, list)):
        name = entry[0] if entry else "cut"
        duration = entry[1] if len(entry) > 1 else None
        return normalize_transition(name), duration
    if isinstance(entry, dict):
        name = entry.get("style", entry.get("name", entry.get("transition")))
        return normalize_transition(name), entry.get("duration")
    return normalize_transition(getattr(entry, "style", None)), \
        getattr(entry, "duration", None)


def resolve_transitions(durations: Sequence[float],
                        transitions: Optional[Sequence]) -> List[dict]:
    """Resolve boundary entries to canonical, clamped transition dicts.

    Returns one ``{"name", "style", "xfade", "duration"}`` dict per
    boundary (``len(durations) - 1`` entries).  Durations default to the
    registry default when unspecified and are clamped to 45% of the
    shorter adjacent clip so an xfade can never swallow a whole shot.
    Cuts and non-positive durations resolve to duration 0.
    """
    durations = [max(0.0, float(d or 0.0)) for d in durations]
    if not durations:
        raise ValueError("durations must contain at least one clip")
    boundaries = len(durations) - 1
    if transitions is None:
        transitions = [{"style": "cut", "duration": 0.0}] * boundaries
    if len(transitions) != boundaries:
        raise ValueError(
            f"expected {boundaries} transitions for {len(durations)} "
            f"clips, got {len(transitions)}")
    resolved = []
    for i, entry in enumerate(transitions):
        name, requested = _entry_parts(entry)
        spec = TRANSITIONS[name]
        if requested is None:
            requested = spec.default_duration
        try:
            duration = float(requested)
        except (TypeError, ValueError):
            duration = spec.default_duration
        cap = 0.45 * min(durations[i], durations[i + 1])
        duration = max(0.0, min(duration, cap))
        if name == "cut" or duration <= 0.01:
            name, duration = "cut", 0.0
        resolved.append({
            "name": name,
            "style": name,
            "xfade": TRANSITIONS[name].xfade,
            "duration": duration,
        })
    return resolved


def build_xfade_chain(durations: Sequence[float],
                      transitions: Optional[Sequence] = None,
                      out_label: str = "vout",
                      fps: int = 30) -> Tuple[str, float, str]:
    """Build an xfade/concat filter graph joining ``[0:v]``..``[n-1:v]``.

    ``transitions`` holds one entry per boundary: a dict with
    ``style``/``name`` and ``duration``, a bare name string, a
    ``(name, duration)`` tuple, or ``None`` for a cut.  Returns
    ``(filter_complex, total_duration, out_label)`` where the total
    accounts for transition overlaps: ``sum(durations) - sum(overlaps)``.
    Inputs must already share size; fps/pixel format/SAR are normalised
    here because xfade rejects mismatched frame rates (zoompan segment
    files report avg fps slightly off nominal, which failed real joins).
    """
    durations = [max(0.0, float(d or 0.0)) for d in durations]
    resolved = resolve_transitions(durations, transitions)
    normalise = (f"fps={int(fps)},format=yuv420p,setsar=1,"
                 "settb=AVTB,setpts=PTS-STARTPTS")
    if len(durations) == 1:
        return (f"[0:v]{normalise}[{out_label}]",
                durations[0], out_label)
    filters = []
    for i in range(len(durations)):
        filters.append(f"[{i}:v]{normalise}[v{i}]")
    current = "v0"
    total = durations[0]
    for i in range(1, len(durations)):
        entry = resolved[i - 1]
        label = out_label if i == len(durations) - 1 else f"x{i}"
        if entry["duration"] <= 0.01:
            filters.append(
                f"[{current}][v{i}]concat=n=2:v=1:a=0[{label}]")
            total += durations[i]
        else:
            offset = max(0.0, total - entry["duration"])
            filters.append(
                f"[{current}][v{i}]xfade=transition={entry['xfade']}:"
                f"duration={entry['duration']:.3f}:offset={offset:.3f}"
                f"[{label}]")
            total += durations[i] - entry["duration"]
        current = label
    return ";".join(filters), total, out_label


def build_acrossfade_chain(durations: Sequence[float],
                           transitions: Optional[Sequence] = None,
                           out_label: str = "aout") -> Tuple[str, float, str]:
    """Audio twin of :func:`build_xfade_chain` joining ``[0:a]``..``[n-1:a]``.

    Uses ``acrossfade`` with the same (clamped) durations as the video
    chain so narration stays in sync with the picture; cut boundaries
    concat.  Each input is normalised to 48 kHz stereo float first so
    acrossfade/concat never see mismatched formats.
    """
    durations = [max(0.0, float(d or 0.0)) for d in durations]
    resolved = resolve_transitions(durations, transitions)
    normalise = ("aresample=48000,aformat=sample_fmts=fltp:"
                 "channel_layouts=stereo,asetpts=PTS-STARTPTS")
    if len(durations) == 1:
        return f"[0:a]{normalise}[{out_label}]", durations[0], out_label
    filters = [f"[{i}:a]{normalise}[a{i}]" for i in range(len(durations))]
    current = "a0"
    total = durations[0]
    for i in range(1, len(durations)):
        entry = resolved[i - 1]
        label = out_label if i == len(durations) - 1 else f"ax{i}"
        if entry["duration"] <= 0.01:
            filters.append(
                f"[{current}][a{i}]concat=n=2:v=0:a=1[{label}]")
            total += durations[i]
        else:
            filters.append(
                f"[{current}][a{i}]acrossfade=d={entry['duration']:.3f}:"
                f"c1=tri:c2=tri[{label}]")
            total += durations[i] - entry["duration"]
        current = label
    return ";".join(filters), total, out_label
