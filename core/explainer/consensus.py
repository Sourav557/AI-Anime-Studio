"""Consensus-verified vision facts for explainer narration (v5).

Root cause of the v4 5/10 output: one small vision model hallucinated
a description ("girl", "shield", "bouquet", "giant") and narration was
built on that false evidence. Deterministic gates downstream cannot
catch a wrong description, because every later check compares the
narration against the same wrong evidence.

v5 therefore never narrates from a single description:

* every candidate beat is described independently twice (different
  model when available, else different frames + prompt), each time as
  a structured checklist over a CLOSED vocabulary;
* only facts both descriptions agree on survive ("consensus facts");
* disagreement degrades to neutral narration or beat replacement;
* narration is assembled deterministically from consensus facts only,
  so risky specifics (shield/bouquet/girl/giant/castle...) can only
  appear when both descriptions and the checklist support them;
* each beat carries a confidence score; publishable mode requires a
  high average and no beat below threshold.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

# ---------------------------------------------------------------- vocab
PEOPLE_VALUES = ("0", "1", "2", "many", "unknown")
SUBJECT_VALUES = ("man", "woman", "person", "group", "none", "unknown")
ACTION_VALUES = (
    "standing", "walking", "running", "flying", "falling", "sitting",
    "holding", "reaching", "watching", "talking", "fighting",
    "climbing", "pointing", "turning", "none", "unknown",
)
SETTING_VALUES = (
    "city", "indoors", "landscape", "sky", "night", "bridge",
    "rooftop", "forest", "desert", "unknown",
)
OBJECT_VALUES = (
    "glowing object", "device", "building", "tree", "vehicle",
    "weapon", "none", "unknown",
)

# Specifics that small vision models hallucinate most. They may only
# be narrated when consensus + checklist both support them; the
# closed-vocabulary narration builder never emits them at all.
RISKY_SPECIFICS = {
    "shield", "bouquet", "girl", "giant", "castle", "sword", "crown",
    "dress", "robe", "battlefield", "combat", "warrior", "princess",
    "dragon", "monster", "throne", "chandelier", "airship",
}

CHECKLIST_PROMPT = (
    "Look at this animation frame. Answer ONLY in this exact format, "
    "one field per line, choosing only from the listed values:\n"
    "PEOPLE: 0 or 1 or 2 or many or unknown\n"
    "SUBJECT: man or woman or person or group or none or unknown\n"
    "ACTION: standing or walking or running or flying or falling or "
    "sitting or holding or reaching or watching or talking or "
    "fighting or climbing or pointing or turning or none or unknown\n"
    "SETTING: city or indoors or landscape or sky or night or bridge "
    "or rooftop or forest or desert or unknown\n"
    "OBJECT: glowing object or device or building or tree or vehicle "
    "or weapon or none or unknown\n"
    "CLEAR: yes or no\n"
    "Choose unknown/none whenever you are not sure. "
    "Do not invent people, objects or actions that are not visible."
)

CHECKLIST_PROMPT_B = (
    "Describe this cartoon still using ONLY the checklist below. "
    "Pick the single best value per line; if the frame is blurry, "
    "abstract or you cannot tell, pick unknown.\n"
    "PEOPLE: 0|1|2|many|unknown\n"
    "SUBJECT: man|woman|person|group|none|unknown\n"
    "ACTION: standing|walking|running|flying|falling|sitting|"
    "holding|reaching|watching|talking|fighting|climbing|pointing|"
    "turning|none|unknown\n"
    "SETTING: city|indoors|landscape|sky|night|bridge|rooftop|"
    "forest|desert|unknown\n"
    "OBJECT: glowing object|device|building|tree|vehicle|weapon|"
    "none|unknown\n"
    "CLEAR: yes|no\n"
    "No other text. Never guess a specific object or gender."
)

_FIELDS = {
    "people": PEOPLE_VALUES,
    "subject": SUBJECT_VALUES,
    "action": ACTION_VALUES,
    "setting": SETTING_VALUES,
    "object": OBJECT_VALUES,
}
_WEIGHTS = {"people": 0.22, "subject": 0.18, "action": 0.30,
            "setting": 0.15, "object": 0.15}

# Free-text description -> closed-vocabulary facts. Used to turn a
# legacy WHO/ACTION/... description into checklist facts so it can be
# cross-checked against an independent checklist answer.
_SYNONYMS = {
    "subject": [
        ("group", r"\b(crowd|group|people|figures|audience)\b"),
        ("woman", r"\b(woman|girl|lady|female|elderly woman)\b"),
        ("man", r"\b(man|guy|male|boy)\b"),
        ("person", r"\b(person|figure|hero|protagonist|character)\b"),
        ("none", r"\b(no people|empty landscape|title card)\b"),
    ],
    "action": [
        ("running", r"\brun(ning|s)?\b"),
        ("flying", r"\b(fly(ing)?|floating|soaring)\b"),
        ("falling", r"\bfall(ing|s)?\b"),
        ("walking", r"\b(walk(ing|s)?|crossing)\b"),
        ("climbing", r"\bclimb(ing|s)?\b"),
        ("reaching", r"\breach(ing|es)?\b"),
        ("holding", r"\b(hold(ing|s)?|grip|carrying)\b"),
        ("pointing", r"\bpoint(ing|s)?\b"),
        ("watching", r"\b(watch(ing)?|looking|staring|gazing)\b"),
        ("talking", r"\b(talk(ing|s)?|speaking)\b"),
        ("fighting", r"\b(fight(ing)?|combat|battle|duel)\b"),
        ("turning", r"\bturn(ing|s)?\b"),
        ("sitting", r"\bsit(ting|s)?\b"),
        ("standing", r"\b(stand(ing|s)?|stationary|still)\b"),
    ],
    "setting": [
        ("bridge", r"\bbridge\b"),
        ("rooftop", r"\broof(top)?\b"),
        ("forest", r"\b(forest|trees|woodland)\b"),
        ("desert", r"\b(desert|dunes)\b"),
        ("night", r"\b(night|dark sky|stormy night)\b"),
        ("city", r"\b(city|cityscape|skyline|buildings|street)\b"),
        ("indoors", r"\b(room|chamber|hall|indoors|interior)\b"),
        ("sky", r"\b(sky|clouds)\b"),
        ("landscape", r"\b(landscape|field|mountains|horizon)\b"),
    ],
    "object": [
        ("glowing object",
         r"\b(glowing|glow|orb|sphere|golden object|light)\b"),
        ("weapon", r"\b(sword|shield|weapon|gun)\b"),
        ("vehicle", r"\b(vehicle|airship|plane|train|car)\b"),
        ("device", r"\b(device|machine|mechanism)\b"),
        ("tree", r"\btree\b"),
        ("building", r"\b(building|castle|tower)\b"),
    ],
}


def parse_checklist(raw: str) -> Dict[str, str]:
    """Parse a checklist answer into closed-vocabulary facts.

    Anything unparseable or outside the closed lists becomes
    "unknown" -- a malformed answer must lower confidence, never
    smuggle a free-text claim into narration.
    """
    facts = {field: "unknown" for field in _FIELDS}
    facts["clear"] = "no"
    text = str(raw or "")
    for field, allowed in _FIELDS.items():
        match = re.search(rf"{field}\s*:\s*([A-Za-z0-9 ]+)", text, re.I)
        if not match:
            continue
        value = re.sub(r"\s+", " ", match.group(1)).strip().lower()
        # Longest allowed value that the answer starts with wins, so
        # "glowing object in hand" still parses, "girl" never does.
        for candidate in sorted(allowed, key=len, reverse=True):
            if value == candidate or value.startswith(candidate + " "):
                facts[field] = candidate
                break
    clear = re.search(r"clear\s*:\s*(yes|no)", text, re.I)
    if clear:
        facts["clear"] = clear.group(1).lower()
    if facts["people"] == "0":
        facts["subject"] = "none"
    if facts["people"] == "many" and facts["subject"] in (
            "man", "woman", "person", "unknown"):
        facts["subject"] = "group"
    return facts


def facts_from_description(text: str) -> Dict[str, str]:
    """Map a free-text vision description onto the closed vocabulary."""
    low = str(text or "").lower()
    facts = {field: "unknown" for field in _FIELDS}
    facts["clear"] = "no"
    for field, patterns in _SYNONYMS.items():
        for value, pattern in patterns:
            if re.search(pattern, low):
                facts[field] = value
                break
    if re.search(r"\b(crowd|group of|many people)\b", low):
        facts["people"] = "many"
    elif re.search(r"\b(two|both|pair)\b", low):
        facts["people"] = "2"
    elif facts["subject"] in ("man", "woman", "person"):
        facts["people"] = "1"
    elif facts["subject"] == "none":
        facts["people"] = "0"
    return facts


def _agree(field: str, a: str, b: str) -> Optional[str]:
    """Consensus value for one field, or None on disagreement.

    Gender is only kept when both agree exactly; man-vs-person
    degrades to the neutral "person", never to a guessed gender.
    """
    if a == "unknown" or b == "unknown":
        return None
    if a == b:
        return a
    if field == "subject" and {a, b} <= {"man", "woman", "person"}:
        return "person"
    if field == "people" and {a, b} <= {"2", "many"}:
        return "many"
    if field == "action" and {a, b} <= {"standing", "watching"}:
        return "standing"
    if field == "setting" and {a, b} <= {"city", "bridge", "rooftop"}:
        return "city"
    if field == "setting" and {a, b} <= {"landscape", "forest",
                                          "desert"}:
        return "landscape"
    return None


def consensus_facts(first: Dict[str, str],
                    second: Dict[str, str]) -> Dict[str, Any]:
    """Merge two independent checklist answers into consensus facts.

    Returns agreed facts, disagreements, and a confidence score in
    [0, 1]. A field only one description could answer contributes
    nothing: single-source facts are exactly what hallucinated in v4.
    """
    agreed: Dict[str, str] = {}
    disagreements: List[str] = []
    score = 0.0
    for field, weight in _WEIGHTS.items():
        a = str(first.get(field, "unknown"))
        b = str(second.get(field, "unknown"))
        value = _agree(field, a, b)
        if value is not None:
            agreed[field] = value
            # Exact agreement is stronger than a degraded neutral.
            score += weight if a == b else weight * 0.7
        else:
            agreed[field] = "unknown"
            if a != "unknown" and b != "unknown":
                disagreements.append(f"{field}:{a}!={b}")
    clear_bonus = 0.05 if (first.get("clear") == "yes"
                           and second.get("clear") == "yes") else 0.0
    confidence = round(min(1.0, score + clear_bonus), 3)
    return {"facts": agreed, "disagreements": disagreements,
            "confidence": confidence,
            "first": dict(first), "second": dict(second)}


# ------------------------------------------------------------- narration
_SUBJECT_PHRASE = {
    "man": "The man", "woman": "The woman", "person": "The hero",
    "group": "The group", "none": "The scene",
}
_ACTION_PHRASE = {
    "standing": "stands still", "walking": "walks forward",
    "running": "runs", "flying": "flies through the air",
    "falling": "falls", "sitting": "sits",
    "holding": "holds on", "reaching": "reaches out",
    "watching": "watches", "talking": "talks",
    "fighting": "fights", "climbing": "climbs",
    "pointing": "points", "turning": "turns",
}
_SETTING_PHRASE = {
    "city": "in the city", "indoors": "indoors",
    "landscape": "in the open landscape", "sky": "under the sky",
    "night": "in the night", "bridge": "on the bridge",
    "rooftop": "on the rooftop", "forest": "among the trees",
    "desert": "in the desert",
}
_OBJECT_PHRASE = {
    "glowing object": "a glowing object", "device": "a device",
    "building": "a tall building", "tree": "a tree",
    "vehicle": "a vehicle", "weapon": "a weapon",
}


# CLIP rich label -> concrete narration detail (v6). Only labels
# CLIP verified on the actual frames may appear here.
_LABEL_DETAIL = {
    "glowing circular device":
        "a glowing circular device fills the frame",
    "face close-up": "the camera holds on one face",
    "red-haired man": "the red-haired man",
    "old woman": "an old woman with white hair",
    "airplane": "a plane cuts across the sky",
    "crowd watching": "a crowd watches",
    "rain": "rain streaks through the dark",
    "lightning": "lightning splits the sky",
    "bridge at sunset": "on a bridge at sunset",
    "city rooftops": "above the city rooftops",
    "open landscape": "across the open landscape",
    "falling through sky": "falling through the sky",
    "flying through sky": "flying through the sky",
    "holding glowing object": "holding a glowing object",
    "large machine": "against a towering machine",
    "night sky": "under a dark night sky",
    "two people together": "two figures stand together",
    "person walking alone": "one figure walks alone",
    "storm clouds": "storm clouds gather overhead",
}


def narration_from_consensus(consensus: Dict[str, Any], role: str = "",
                             identity: str = "The hero",
                             variant: int = 0,
                             max_words: int = 16,
                             clip_labels: Optional[Sequence[str]] = None,
                             ) -> str:
    """One simple complete sentence from consensus facts only.

    Deterministic assembly is deliberate: an LLM paraphrase of false
    evidence was the v4 failure. Templates cannot invent a shield.
    """
    facts = consensus.get("facts", {}) if isinstance(
        consensus, dict) else {}
    subject_value = facts.get("subject", "unknown")
    subject = _SUBJECT_PHRASE.get(subject_value, identity)
    if subject_value in ("person", "man", "woman"):
        # One consistent identity across beats; gender from a small
        # vision model churns, the hero does not.
        subject = identity
    action = _ACTION_PHRASE.get(facts.get("action", ""))
    setting = _SETTING_PHRASE.get(facts.get("setting", ""))
    obj = _OBJECT_PHRASE.get(facts.get("object", ""))
    people = facts.get("people", "unknown")

    labels = [l for l in (clip_labels or []) if l in _LABEL_DETAIL]
    detail = _LABEL_DETAIL[labels[0]] if labels else ""
    concrete = labels and labels[0] in (
        "glowing circular device", "face close-up", "airplane",
        "old woman", "crowd watching", "large machine")
    if detail and (subject_value == "none" or people == "0"
                   or not action or concrete):
        # Concrete CLIP-verified detail leads; existence+setting
        # lines ("the hero is in the city") are content-free.
        sentence = detail[:1].upper() + detail[1:] + "."
        if action and subject_value != "none" and concrete:
            sentence = sentence.rstrip(".") + \
                f", while {subject.lower()} {action}."
        elif action and subject_value != "none":
            sentence = (f"{subject} {action}, and {detail}."
                        if not detail.startswith(("a ", "the ",
                                                  "one ", "two "))
                        else sentence)
    elif subject_value == "none" or people == "0":
        core = "The scene opens on " + (
            setting.replace("in the ", "the ").replace("on the ",
                                                       "the ")
            if setting else "a quiet place")
        if obj:
            core += f", with {obj} in view"
        sentence = core + "."
    elif action:
        sentence = f"{subject} {action}"
        if facts.get("action") == "holding" and obj:
            sentence = f"{subject} holds {obj}"
        elif facts.get("action") == "reaching" and obj:
            sentence = f"{subject} reaches toward {obj}"
        elif obj and facts.get("action") in (
                "standing", "watching", "walking"):
            sentence += f" near {obj}"
        if setting:
            sentence += f" {setting}"
        sentence += "."
    elif setting:
        sentence = f"{subject} is {setting}."
    else:
        sentence = f"{subject} is here, and the moment holds."
    # Second sentence: narrative framing from agreed facts only
    # (people count / setting / object), never new specifics.
    # One terse sentence per beat made a 24s recap from a 42s
    # target and read as captions, not narration.
    seconds = [
        "Alone, he has to carry this moment himself.",
        "One wrong move here changes everything after it.",
        "The story narrows to this figure and this choice.",
        "It looks quiet, but the direction is shifting.",
        "What he does next matters more than what came before.",
        "There is no easy way back from here.",
    ]
    group_seconds = [
        "Everyone here is watching the same moment unfold.",
        "The crowd gives the moment its weight.",
        "No one here looks away from what is happening.",
    ]
    if people == "many" or subject_value == "group":
        second = group_seconds[variant % len(group_seconds)]
    elif people == "2":
        second = "The two of them share the frame and the tension."
    elif people == "1" and subject_value != "none":
        second = seconds[variant % len(seconds)]
    elif obj:
        second = "It is the one thing that stands out here."
    elif setting:
        second = "The place itself sets the mood for what follows."
    else:
        second = ""
    if second and role not in ("hook", "cliffhanger"):
        sentence = sentence + " " + second
    if role == "hook":
        sentence = sentence.rstrip(".") + \
            ", and nobody yet knows why. What happens next?"
    elif role == "cliffhanger":
        sentence = sentence.rstrip(".") + \
            ", and the answer is still missing. What happens next?"
    # Fit the line to the slice that must play under it: a long line
    # over a short shot forces slow-motion and fails sync gates.
    if len(sentence.split()) > max_words and ", while " in sentence:
        head = sentence.split(", while ")[0] + "."
        if role in ("hook", "cliffhanger"):
            head = head.rstrip(".") + ". What happens next?"
        if len(head.split()) >= 5:
            sentence = head
    if len(sentence.split()) > max_words and ". " in sentence:
        parts = sentence.split(". ")
        first = parts[0] + "."
        if role in ("hook", "cliffhanger") and \
                sentence.rstrip().endswith("?"):
            first = first.rstrip(".") + ". What happens next?"
        if len(first.split()) >= 6:
            sentence = first
    return sentence


def closed_vocab_issues(text: str,
                        consensus: Dict[str, Any]) -> List[str]:
    """Risky specifics in narration that consensus does not support."""
    facts = consensus.get("facts", {}) if isinstance(
        consensus, dict) else {}
    supported = set()
    if facts.get("object") == "weapon":
        supported |= {"sword", "shield", "weapon"}
    if facts.get("subject") == "woman":
        supported |= {"woman"}
    if facts.get("setting") == "building":
        supported |= {"building"}
    issues = []
    for word in sorted(RISKY_SPECIFICS):
        if re.search(rf"\b{word}\b", str(text or ""), re.I) \
                and word not in supported:
            issues.append(f"risky_specific:{word}")
    return issues


# ------------------------------------------------------------ beat pool
def candidate_score(shot: Dict[str, Any],
                    consensus: Optional[Dict[str, Any]] = None) -> float:
    """Rank a candidate beat: consensus confidence first, then
    story importance and visual clarity. Ambiguous beats sink."""
    confidence = float((consensus or {}).get("confidence", 0.0))
    clarity = 0.0
    brightness = float(shot.get("brightness", 0.5))
    if 0.12 <= brightness <= 0.9:
        clarity += 0.15
    if shot.get("faces") or float(shot.get("face_area", 0)) > 0:
        clarity += 0.15
    motion = float(shot.get("motion", 0))
    if 0.02 <= motion <= 0.6:
        clarity += 0.10
    duration = float(shot.get("duration", 0))
    if 3.0 <= duration <= 6.5:
        clarity += 0.10
    elif duration < 1.8 or duration > 9.0:
        clarity -= 0.20
    clip = float(shot.get("clip_score", -1))
    clip_bonus = 0.35 * clip if clip >= 0 else 0.0
    return round(0.45 * confidence
                 + 0.25 * float(shot.get("importance", 0))
                 + clarity + clip_bonus, 4)


def select_verified_beats(candidates: Sequence[Dict[str, Any]],
                          count: int, duration: float,
                          min_confidence: float = 0.45,
                          climax_time: Optional[float] = None,
                          ending_time: Optional[float] = None,
                          ) -> List[Dict[str, Any]]:
    """Pick the best verified arc from an oversampled candidate pool.

    Candidates are dicts with shot + consensus. Beats below the
    confidence floor are discarded, not narrated. Selection keeps
    chronological/causal order, one beat per story window, and
    prefers verified shots near the climax/ending signals. Fewer
    verified beats is acceptable: quality over duration.
    """
    verified = [c for c in candidates
                if float(c.get("consensus", {}).get(
                    "confidence", 0)) >= min_confidence
                # v6: CLIP-vetoed candidates never narrate.
                and c.get("clip_pass", True)]
    if not verified or count <= 0:
        return []
    verified.sort(key=lambda c: c["shot"]["start"])
    chosen: List[Dict[str, Any]] = []
    used = set()
    for i in range(count):
        lo = duration * i / count
        hi = duration * (i + 1) / count
        window = [c for c in verified
                  if c["shot"]["id"] not in used
                  and lo <= (c["shot"]["start"]
                             + c["shot"]["end"]) / 2 < hi]
        if not window:
            continue

        def rank(c: Dict[str, Any], index: int = i) -> float:
            score = candidate_score(c["shot"], c.get("consensus"))
            centre = (c["shot"]["start"] + c["shot"]["end"]) / 2
            if index == count - 2 and climax_time is not None:
                score += max(0.0, 0.25 - abs(centre - climax_time)
                             / 120.0)
            if index == count - 1 and ending_time is not None:
                score += max(0.0, 0.25 - abs(centre - ending_time)
                             / 120.0)
            if index == 0:  # hook: strongest clear visual
                score += 0.2 * min(1.0, float(
                    c["shot"].get("motion", 0)) * 2)
            return score

        best = max(window, key=rank)
        used.add(best["shot"]["id"])
        chosen.append(best)
    chosen.sort(key=lambda c: c["shot"]["start"])
    return chosen


# ---------------------------------------------------------------- voice
def tempo_factor(words: int, seconds: float,
                 target_wpm: float = 150.0) -> float:
    """ffmpeg atempo factor to bring measured speech to target wpm.

    Piper ignores rate settings and measured ~200 wpm in v4; slowing
    the rendered audio is the reliable correction. Clamped so the
    voice never turns to sludge or chipmunk.
    """
    if words <= 0 or seconds <= 0:
        return 1.0
    wpm = words / seconds * 60.0
    if 135.0 <= wpm <= 165.0:
        return 1.0
    return round(max(0.65, min(1.15, target_wpm / wpm)), 3)


def measured_wpm(words: int, seconds: float) -> float:
    if words <= 0 or seconds <= 0:
        return 0.0
    return round(words / seconds * 60.0, 1)


# ---------------------------------------------------------------- models
RECOMMENDED_VISION_MODELS = ("qwen2.5vl:7b", "llama3.2-vision",
                             "qwen2.5vl:3b")


def model_advice(available: Sequence[str],
                 current: str = "") -> Dict[str, Any]:
    """Recommend a vision model and warn about the 3B ceiling."""
    names = [str(n) for n in available]
    installed = next((m for m in RECOMMENDED_VISION_MODELS
                      if any(n.startswith(m) for n in names)), "")
    # Recommend the best model even when it needs pulling: silently
    # settling for the installed 3B is how v4 shipped hallucinations.
    recommended = "qwen2.5vl:7b"
    warning = ""
    if current.endswith(":3b") or "moondream" in current:
        warning = (
            f"Vision model {current} is small and hallucinates "
            "people/objects; consensus verification reduces but "
            "cannot remove that ceiling. On a GPU, pull "
            "qwen2.5vl:7b or llama3.2-vision for publishable "
            "quality.")
    return {"available": names, "current": current,
            "recommended": recommended,
            "recommended_installed": bool(
                installed and installed == recommended),
            "best_installed": installed,
            "warning": warning}
