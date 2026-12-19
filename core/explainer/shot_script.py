"""Shot-level narration (Explainer v8).

Diagnosis of v7: a BEAT line played over 3-4 shots, and the engine
kept at least two shots per beat even when CLIP said the line did
not match them. So "one face in close-up" played over falling /
airship frames and "rain in the dark" played over the old woman.
Beat-level abstraction IS the flaw: a line cannot describe shots
it was not written from.

v8 unit of narration = ONE SHOT. Every shot gets its own clause
(6-10 words, 2-3.5 s) generated only from that shot's consensus
facts + CLIP labels, CLIP-verified against that shot's own
start/mid/end frames. A failing shot is replaced from the spare
pool or dropped -- never narrated around, never kept to fill a
beat. Clauses chain with causal connectors only when adjacent
events share a subject/object; otherwise the clause stands alone,
so no sentence ever spans a shot it does not describe.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.explainer.events import SETTING_PHRASE, _subject_phrase

# Concrete clause per CLIP rich label: describes exactly what the
# label means, nothing more. 6-10 words each.
LABEL_CLAUSE = {
    "glowing circular device": "A glowing circular device fills the frame",
    "face close-up": "The camera holds on one face",
    "red-haired man": "The red-haired hero fills the frame",
    "old woman": "An old woman with white hair appears",
    "airplane": "A plane cuts across the sky",
    "crowd watching": "A crowd watches in complete silence",
    "rain": "Rain falls through the dark",
    "lightning": "Lightning tears across the stormy sky",
    "bridge at sunset": "The bridge stretches into the sunset",
    "city rooftops": "The city rooftops spread out below",
    "open landscape": "The wide landscape opens up ahead",
    "falling through sky": "The hero falls through the sky",
    "flying through sky": "The hero flies through the sky",
    "holding glowing object": "Hands hold a glowing object close",
    "large machine": "A towering machine dominates the frame",
    "empty scenery": "Empty scenery stretches to the horizon",
    "night sky": "The dark night sky fills the frame",
    "two people together": "Two figures stand together in frame",
    "person walking alone": "One figure walks alone through frame",
    "storm clouds": "Storm clouds gather overhead in darkness",
}
ACTION_CLAUSE = {
    "falling": "The hero falls through the air",
    "flying": "The hero flies through the air",
    "running": "The hero runs with urgent speed",
    "walking": "The hero walks forward alone",
    "holding": "The hero holds on tight",
    "reaching": "The hero reaches out slowly",
    "watching": "The hero watches without moving",
    "standing": "The hero stands completely still",
    "turning": "The hero turns toward camera",
    "pointing": "The hero points toward the sky",
    "climbing": "The hero climbs steadily upward",
    "fighting": "The hero fights with full force",
    "talking": "The hero speaks to someone unseen",
    "sitting": "The hero sits in silence",
}
# Connectors allowed only between graph-linked adjacent events.
CONNECTORS = ("Then, ", "But then, ", "Meanwhile, ", "After that, ")


# v9 variety engine: 4 phrasings per label, count-safe (never
# guess how many people: "figures", not "two figures", unless a
# count was independently verified), anti-repeat selection.
LABEL_CLAUSES = {
 "glowing circular device": ["A glowing circular device pulses with light","The device glows at the centre of frame","Light spills from the circular machine","A ring of light dominates the shot"],
 "face close-up": ["The camera holds on one face","A face fills the frame, unmoving","Eyes lock onto something off-screen","One expression carries the whole shot"],
 "red-haired man": ["The red-haired hero stares ahead","Red hair, hard stare, no fear showing","The hero faces the camera head-on","His red hair catches the light"],
 "old woman": ["An old woman with white hair appears","White hair, weathered face, waiting","The old woman watches in silence","Age and patience fill her face"],
 "airplane": ["A plane cuts across the sky","Wings slice through open sky","The aircraft crosses high above","A plane streaks past overhead"],
 "crowd watching": ["A crowd watches in complete silence","Faces in the crowd stare upward","Everyone watching holds their breath","The crowd cannot look away"],
 "rain": ["Rain falls through the dark","Rain streaks down through darkness","The downpour swallows the scene","Rain hammers everything in frame"],
 "lightning": ["Lightning tears across the stormy sky","A bolt splits the storm open","Lightning flashes over the darkness","The sky cracks with lightning"],
 "bridge at sunset": ["The bridge stretches into the sunset","Sunset light floods the bridge","The crossing glows in evening light","A bridge reaches toward the fading sun"],
 "city rooftops": ["City rooftops spread out below","Rooftops stretch to the horizon","The city sprawls beneath the camera","Buildings crowd the skyline below"],
 "open landscape": ["The wide landscape opens up ahead","Open land rolls toward the horizon","The world widens beyond the hero","Empty distance stretches in every direction"],
 "falling through sky": ["The hero falls through the sky","He drops through open air","The fall accelerates toward the ground","Gravity takes him, fast"],
 "flying through sky": ["The hero flies through the sky","He soars through open sky","Flight carries him across the frame","He cuts through the air, airborne"],
 "holding glowing object": ["Hands hold a glowing object close","A glowing object rests in careful hands","Light glows between gripping fingers","The object shines in his hands"],
 "large machine": ["A towering machine dominates the frame","The huge machine looms overhead","Metal and scale dwarf everything nearby","The machine fills the shot completely"],
 "empty scenery": ["Empty scenery stretches to the horizon","Nothing moves in the wide emptiness","The landscape sits silent and bare","Stillness covers the whole scene"],
 "night sky": ["The dark night sky fills the frame","Stars scatter across the darkness","Night swallows the sky above","Darkness stretches overhead"],
 "two people together": ["Figures stand together in frame","They share the frame, side by side","Together in shot, neither moves first","The pair holds the frame together"],
 "person walking alone": ["A figure walks alone through frame","Alone, the walk continues forward","One traveller crosses the empty ground","The lone walk goes on"],
 "storm clouds": ["Storm clouds gather overhead in darkness","Dark clouds churn above","The storm builds across the sky","Clouds darken everything below them"],
 "dragon": ["A dragon spreads its wings wide","The dragon looms over the scene","Wings and scales fill the frame","The dragon watches, unmoving"],
 "desert": ["The desert stretches without mercy","Sand and heat swallow the horizon","The wasteland offers no shelter","Empty desert rolls on forever"],
 "snow mountains": ["Snow mountains tower overhead","Ice and peaks close in around","The frozen heights show no mercy","Snow covers everything in frame"],
 "cave": ["Darkness fills the cave interior","The cave swallows the light","Stone walls close in overhead","Deep inside the cave, silence"],
 "woman with staff": ["A young woman grips her staff","Staff in hand, she stands ready","She faces it, staff raised","The traveller holds her ground"],
 "sword fight": ["Swords clash at full speed","Blades meet and sparks fly","The duel erupts without warning","Steel rings against steel"],
 "forest": ["Tall trees crowd the forest","The forest closes in around","Shadows move between the trees","Deep woods stretch in every direction"],
 "ocean": ["Ocean waves roll toward shore","The sea stretches to the horizon","Waves crash without pause","Open water fills the frame"],
 "fire": ["Flames tear through the scene","Fire consumes everything nearby","The blaze roars out of control","Burning light fills the frame"],
 "village": ["A small village sits below","Houses cluster in the valley","The village waits in quiet","Rooftops of the village spread out"],
}
ACTION_CLAUSES = {
 "falling": ["The hero falls through the air","He plummets, arms fighting the wind","The drop pulls him downward"],
 "flying": ["The hero flies through the air","He soars across the open sky","Flight carries him forward"],
 "running": ["The hero runs with urgent speed","He sprints, no time to look back","Running hard, he pushes forward"],
 "walking": ["The hero walks forward alone","Step by step, he keeps moving","The walk carries him onward"],
 "holding": ["The hero holds on tight","His grip refuses to loosen","He clutches it like a lifeline"],
 "reaching": ["The hero reaches out slowly","His hand stretches toward it","Reaching, he almost touches it"],
 "watching": ["The hero watches without moving","His eyes never leave it","Watching, he waits for the change"],
 "standing": ["The hero stands completely still","He stands his ground, unmoving","Still standing, he faces it down"],
 "turning": ["The hero turns toward camera","He turns, and everything shifts","The turn reveals his expression"],
 "pointing": ["The hero points toward the sky","His finger aims at the threat","Pointing, he marks the danger"],
 "climbing": ["The hero climbs steadily upward","He hauls himself higher","The climb tests every grip"],
 "fighting": ["The hero fights with full force","Blows land, neither side yields","The fight erupts at full speed"],
 "talking": ["The hero speaks, words carrying weight","He says it plainly, no hiding","The words land and change the room"],
 "sitting": ["The hero sits in silence","Seated, he gathers himself","He sits with what happened"],
}
ROLE_TAIL = {"escalation": " And it only gets worse.",
 "reversal": " Then everything changes.",
 "climax": " This is where it breaks open."}
COUNT_WORDS = ("two ", "three ", "one figure", "one face", "one traveller")
def _count_safe(clause, event):
    if event.get("count_verified"): return clause
    low=clause.lower()
    for w in ("two figures","two people"):
        if w in low: return clause.replace("Two figures","Figures").replace("two figures","figures")
    return clause
def _trigrams(text):
    w=re.sub(r"[^a-z ]","",text.lower()).split()
    return {" ".join(w[i:i+3]) for i in range(len(w)-2)}
LABEL_CLAUSE_ALT = {
    "glowing circular device": "The glowing device pulses with light",
    "face close-up": "One face fills the whole frame",
    "red-haired man": "The red-haired hero stares ahead",
    "old woman": "The old woman waits in silence",
    "two people together": "Two figures share the frame",
    "rain": "Rain streaks through the darkness",
    "falling through sky": "The hero drops through open sky",
    "flying through sky": "The hero soars through open sky",
}
SHORT_CLAUSE = {
    "two people together": "Two figures stand together",
    "city rooftops": "City rooftops spread below",
    "glowing circular device": "A glowing device fills frame",
    "red-haired man": "The red-haired hero appears",
    "face close-up": "One face fills frame",
    "old woman": "An old woman appears",
    "rain": "Rain falls in darkness",
}


def clause_for_event(event: Dict[str, Any],
                     identity: str = "The hero",
                     variant: int = 0) -> str:
    """One clause describing ONLY this shot's verified facts."""
    span = float(event.get("shot_end", event.get("end", 0))) - \
        float(event.get("shot_start", event.get("start", 0)))
    short = 0 < span < 2.2
    clause = ""
    for label in event.get("clip_labels", []):
        if short and label in SHORT_CLAUSE and variant == 0:
            clause = SHORT_CLAUSE[label]
            break
        if label in LABEL_CLAUSES:
            options = LABEL_CLAUSES[label]
            clause = options[variant % len(options)]
            break
        if label in LABEL_CLAUSE:
            clause = LABEL_CLAUSE[label]
            break
    if not clause and event.get("action","") in ACTION_CLAUSES:
        options = ACTION_CLAUSES[event["action"]]
        clause = options[variant % len(options)]
    if not clause:
        clause = ACTION_CLAUSE.get(event.get("action", ""), "")
    if not clause:
        subject = _subject_phrase(event)
        if subject:
            clause = subject[:1].upper() + subject[1:] + \
                " fills the frame"
    if not clause and event.get("dialogue"):
        clause = f"{identity} listens as words land"
    if not clause:
        clause = f"{identity} moves through the scene"
    setting = SETTING_PHRASE.get(event.get("setting", ""), "")
    words = clause.split()
    if setting and len(words) < 7 and \
            setting.split()[-1] not in clause.lower():
        clause = f"{clause} {setting}"
    clause = clause.strip().rstrip(".") + "."
    if identity and identity.lower() not in ("the hero", "hero"):
        clause = clause.replace("The hero", identity)
        clause = clause.replace("the hero", identity)
        clause = clause.replace("red-haired hero", identity)
        clause = clause.replace("His red hair", f"{identity}'s hair")
        clause = clause.replace("his hands", "careful hands")
    return _count_safe(clause, event)


def _shares_subject(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    shared = (set(a.get("actors", [])) & set(b.get("actors", []))) | \
             (set(a.get("objects", [])) & set(b.get("objects", []))) | \
             (set(a.get("clip_labels", []))
              & set(b.get("clip_labels", [])))
    shared.discard("unknown")
    return bool(shared)


def chain_clauses(events: Sequence[Dict[str, Any]],
                  identity: str = "The hero",
                  question: str = "") -> List[str]:
    """Per-shot clauses, connector only for linked neighbours.

    Hook clause carries the central question (a question claims
    nothing about the picture); final clause carries the
    cliffhanger question. Descriptive content stays shot-local.
    """
    clauses: List[str] = []
    used_trigrams = set()
    used_roles = set()
    for i, event in enumerate(events):
        # Anti-repeat: try every phrasing, keep the one sharing
        # fewest 3-word phrases with everything already said.
        best, best_cost = None, 10 ** 9
        for variant in range(8):
            cand = clause_for_event(event, identity, variant=variant)
            cost = len(_trigrams(cand) & used_trigrams) * 10
            if cand in clauses: cost += 100
            if cost < best_cost: best, best_cost = cand, cost
            if best_cost == 0: break
        clause = best
        used_trigrams |= _trigrams(clause)
        role = role_for_position(i, len(events))
        _span = float(event.get("shot_end", event.get("end", 0))) - float(event.get("shot_start", event.get("start", 0)))
        if role in ROLE_TAIL and role not in used_roles and _span >= 3.2 \
                and i not in (0, len(events) - 1):
            clause = clause + ROLE_TAIL[role]
            used_roles.add(role)
        span = float(event.get("shot_end", event.get("end", 0))) - \
            float(event.get("shot_start", event.get("start", 0)))
        short = 0 < span < 2.2
        if i > 0 and not short and \
                _shares_subject(events[i - 1], event):
            connector = CONNECTORS[i % len(CONNECTORS)]
            clause = connector + clause[:1].lower() + clause[1:]
        if i == 0 and question:
            clause = clause + " " + question
        if i == len(events) - 1 and len(events) > 1:
            clause = clause + " What happens next?"
        clauses.append(re.sub(r"\s+", " ", clause).strip())
    return clauses


def effective_story_end(shots, duration: float) -> float:
    """Story end excluding a trailing credits/black tail.

    Sintel: story ends ~744s, then one 144s credits shot.
    Coverage against 888s made ">85% ending" impossible without
    narrating credits, so selection never even tried for the
    real ending. A trailing shot >45s (or >8% of runtime)
    starting after 70% is treated as credits.
    """
    if not shots or duration <= 0:
        return duration
    last = max(shots, key=lambda s: float(s.get("start", 0)))
    start, end = float(last.get("start", 0)), float(last.get("end", 0))
    if start >= duration * 0.70 and (end - start) > max(45.0,
                                                        duration * 0.08):
        return start
    return duration


def coverage_report(events: Sequence[Dict[str, Any]],
                    source_duration: float) -> Dict[str, Any]:
    """Story-spine coverage: beginning / climax / ending shown."""
    if not events or source_duration <= 0:
        return {"ok": False, "warnings": ["no events selected"]}
    fracs = [e["start"] / source_duration for e in events]
    climax = max(events, key=lambda e: (e.get("importance", 0),
                                        e["start"]))
    report = {
        "first_frac": round(min(fracs), 3),
        "last_frac": round(max(fracs), 3),
        "climax_frac": round(climax["start"] / source_duration, 3),
        "shots": len(events),
        "warnings": [],
    }
    if report["first_frac"] > 0.15:
        report["warnings"].append(
            f"first shot at {report['first_frac']:.0%} of film "
            "(>15%): beginning not shown")
    if report["climax_frac"] < 0.70:
        report["warnings"].append(
            f"climax shot at {report['climax_frac']:.0%} of film "
            "(<70%): climax may be missing")
    if report["last_frac"] < 0.85:
        report["warnings"].append(
            f"last shot at {report['last_frac']:.0%} of film "
            "(<85%): ending not shown")
    report["ok"] = not report["warnings"]
    return report


def _event_rank(event: Dict[str, Any]) -> float:
    clip = event.get("clip") or {}
    return (float(event.get("confidence", 0)) * 1.5
            + float(event.get("importance", 0))
            + float(clip.get("score", 0) or 0))


def select_spine(events: Sequence[Dict[str, Any]],
                 target_seconds: float,
                 source_duration: float,
                 ) -> Tuple[List[Dict[str, Any]],
                            List[Dict[str, Any]]]:
    """Verified shots in source order covering the whole story.

    Windows across the film, best verified shot per window, then
    force beginning (<15%), climax (>70%) and ending (>85%) slots
    when verified candidates exist there. Returns (selected,
    spares) -- spares replace shots that fail clause verification.
    """
    verified = [e for e in events if e.get("verified")]
    if not verified:
        return [], []
    want = max(12, min(24, round(target_seconds / 2.6)))
    want = min(want, len(verified))
    duration = source_duration or verified[-1]["end"]
    selected: List[Dict[str, Any]] = []
    used = set()
    for i in range(want):
        lo, hi = duration * i / want, duration * (i + 1) / want
        window = [e for e in verified if e["id"] not in used
                  and lo <= (e["start"] + e["end"]) / 2 < hi]
        if not window:
            continue
        best = max(window, key=_event_rank)
        selected.append(best)
        used.add(best["id"])
    # Coverage anchors: beginning, climax, ending.
    anchors = [
        min(verified, key=lambda e: e["start"]),
        max((e for e in verified
             if e["start"] >= duration * 0.70),
            key=lambda e: e.get("importance", 0), default=None),
        max(verified, key=lambda e: e["start"]),
    ]
    for anchor in anchors:
        if anchor is not None and anchor["id"] not in used:
            selected.append(anchor)
            used.add(anchor["id"])
    # Fill to target with best remaining verified shots spaced
    # from those already chosen (windows can be empty where
    # verification discarded everything; clustered verified
    # shots still tell the story in order).
    if len(selected) < want:
        rest = sorted((e for e in verified if e["id"] not in used),
                      key=lambda e: -_event_rank(e))
        for event in rest:
            if len(selected) >= want:
                break
            if all(abs(event["start"] - s["start"]) >= 3.0
                   for s in selected):
                selected.append(event)
                used.add(event["id"])
    selected.sort(key=lambda e: e["start"])
    # De-duplicate near-identical adjacent shots (same label+action
    # within 4 s) -- repetition is a flaw, keep the stronger one,
    # unless that would drop below 10 shots.
    deduped: List[Dict[str, Any]] = []
    for event in selected:
        prev = deduped[-1] if deduped else None
        if prev and len(selected) > 10 \
                and event["start"] - prev["start"] < 4.0 \
                and clause_for_event(event) == clause_for_event(prev):
            if _event_rank(event) > _event_rank(prev):
                deduped[-1] = event
            continue
        deduped.append(event)
    selected = deduped
    spares = sorted((e for e in verified
                     if e["id"] not in {s["id"] for s in selected}),
                    key=lambda e: -_event_rank(e))
    return selected, spares


def role_for_position(index: int, total: int) -> str:
    if index == 0:
        return "hook"
    if index == total - 1:
        return "cliffhanger"
    frac = index / max(1, total - 1)
    if frac < 0.3:
        return "promise"
    if frac < 0.55:
        return "escalation"
    if frac < 0.8:
        return "reversal"
    return "climax"


def trim_to_target(lines, segments, target_seconds):
    """Drop lowest-confidence middle shots until total duration
    fits target x1.12. Hook/cliffhanger always kept. More shots
    must not mean a longer-than-asked video (v9 first run: 75s
    for a 55s target)."""
    lines, segments = list(lines), list(segments)
    def total():
        return sum(s["duration"] for s in segments)
    while len(lines) > 10 and total() > target_seconds * 1.12:
        middle = range(1, len(lines) - 1)
        worst = min(middle, key=lambda i: float(
            lines[i].get("confidence") or 0.5))
        del lines[worst], segments[worst]
    for i, seg in enumerate(segments):
        seg["beat"] = i
        seg["narration_index"] = i
    cursor = 0.0
    for seg in segments:
        seg["timeline_start"] = round(cursor, 3)
        cursor += seg["duration"] - float(
            seg.get("transition_seconds", 0.08))
    return lines, segments


def trim_clause_for_span(clause: str, span: float) -> str:
    """Words must fit the slice at >=0.85x (no slow-mo refit).

    ~2.5 words/sec narration; a 2.6s slice carries ~7 words
    including hook/cliffhanger question. Role tails go first.
    """
    if span <= 0:
        return clause
    budget = max(7, int(span * 2.5 / 0.85))
    if len(clause.split()) <= budget:
        return clause
    clause = re.sub(r" (And it only gets worse\.|Then everything "
                    r"changes\.|This is where it breaks open\.)$",
                    "", clause)
    # Keep a trailing question, shorten the descriptive part.
    m = re.match(r"^(.*?[.!])\s+(.*\?)$", clause)
    if m:
        head, question = m.group(1), m.group(2)
        room = max(3, budget - len(question.split()))
        words = head.rstrip(".").split()[:room]
        while words and words[-1].lower() in (
                "as", "it", "from", "to", "the", "a", "in", "on",
                "with", "and", "toward", "into", "through", "each"):
            words.pop()
        if len(words) < 4:
            return clause  # fragment worse than slight slow-mo
        return " ".join(words).rstrip(",") + ". " + question
    words = clause.rstrip(".").split()[:budget]
    while words and words[-1].lower() in (
            "as", "it", "from", "to", "the", "a", "in", "on",
            "with", "and", "toward", "into", "through", "each"):
        words.pop()
    return " ".join(words).rstrip(",") + "."
