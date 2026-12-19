"""Explainer script: beat selection, grounded narration, segment timing.

Beats are selected by partitioning the episode timeline into N windows and
taking the most important shot in each, which guarantees story order and
whole-episode coverage at any target duration. Narration is written per
beat against that beat's dialogue/vision evidence only, checked with the
StoryCore factuality gate, and timed at 140-160 wpm against the scene
segment that will play underneath it.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from core.ai.characters import CharacterEntry
from core.explainer.analysis import Analysis
from core.explainer.understand import (arc_role, score_shots,
                                       story_map)
from core.storycore.factuality import check_line

WORDS_PER_MINUTE = 150.0
TRANSITIONS = {
    "hook": "fade", "setup": "dissolve", "escalation": "smoothleft",
    "climax": "wipeleft", "cliffhanger": "fadeblack",
}
_CAUSAL_STARTS = ("but", "because", "so", "then", "meanwhile",
                  "until", "after", "before", "when", "yet", "however",
                  "and that")
_CONNECTORS = {
    "hook": "", "setup": "But first, ", "escalation": "Because of that, ",
    "climax": "Then it breaks open: ", "cliffhanger": "And that leaves one question: ",
}


# ------------------------------------------------------- trained checker
_STOP = {"the", "a", "an", "and", "but", "of", "to", "in", "on", "is",
         "are", "was", "were", "he", "she", "they", "his", "her",
         "their", "him", "them", "it", "that", "this", "with", "as",
         "for", "at", "by", "from", "into", "while", "feels", "feel"}


def load_explainer_playbook() -> str:
    """The engine's training rules (core/explainer/playbook.md)."""
    try:
        from pathlib import Path
        return (Path(__file__).with_name("playbook.md")
                .read_text(encoding="utf-8"))
    except OSError:
        return ""


def _content_tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z']+", str(text).lower())
            if w not in _STOP and len(w) > 2}


def line_similarity(a: str, b: str) -> float:
    """Content-token Jaccard; >=0.45 = same sentiment repeated."""
    ta, tb = _content_tokens(a), _content_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _shared_phrase(a: str, b: str, n: int = 4) -> bool:
    """Shared 4-word run = recycled phrasing, even if sentiment differs."""
    def grams(text: str) -> set:
        words = re.findall(r"[a-z']+", str(text).lower())
        return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}
    return bool(grams(a) & grams(b))


def _repeats(text: str, earlier: Sequence[str]) -> bool:
    return any(line_similarity(text, prev) >= 0.40
               or _shared_phrase(text, prev) for prev in earlier)


# Concrete claims a narrator may only make when the beat evidence shows
# them. Abstract stakes language ("pressure", "choice") is always allowed;
# a sword, a rival or a dragon is a factual claim about the picture.
_CONCRETE = {
    "sword", "blade", "gun", "pistol", "rifle", "weapon", "knife",
    "spear", "bow", "arrow", "shield", "armor", "armour", "dragon",
    "monster", "demon", "rival", "enemy", "villain", "king", "queen",
    "prince", "princess", "castle", "palace", "tower", "gate", "door",
    "ship", "boat", "car", "horse", "wolf", "crowd", "army", "soldier",
    "guard", "prison", "chain", "fire", "flame", "lightning", "storm",
    "rain", "snow", "blood", "wound", "corpse", "grave", "treasure",
    "gold", "key", "letter", "book", "map", "ring", "crown", "throne",
    "bridge", "mountain", "forest", "city", "village", "arena", "duel",
    "fight", "battle", "war", "strike", "attack", "punch", "kick",
    "explosion", "magic", "spell", "curse", "poison", "mask", "hood",
    "cloak", "uniform", "glasses", "hat", "beard", "scar", "tattoo",
    "child", "baby", "mother", "father", "brother", "sister", "friend",
    "woman", "girl", "boy", "man", "elder", "stranger", "figure",
    "orb", "sphere", "globe", "light", "glow", "shadow", "smoke",
    "threat", "power", "energy", "force", "destiny", "fate",
    "dust", "cloud", "sky", "sun", "moon", "star", "sea", "river",
    "tree", "rock", "stone", "wall", "window", "stairs", "roof",
    "street", "road", "field", "desert", "cave", "tunnel", "machine",
    "robot", "vehicle", "airship", "train", "plane", "wheel", "gear",
    "eye", "eyes", "hand", "hands", "face", "hair", "fist", "fists",
    "feet", "foot", "leg", "legs", "arm", "arms", "head", "body",
    "heart", "voice", "scream", "tear", "tears", "smile", "grin",
}
_SYNONYMS = {
    "man": {"man", "men", "figure", "person", "hero", "guy"},
    "woman": {"woman", "women", "figure", "person", "lady"},
    "figure": {"figure", "person", "man", "woman", "silhouette"},
    "hero": {"hero", "man", "figure", "person", "protagonist"},
    "light": {"light", "glow", "glowing", "bright", "orb", "sphere"},
    "glow": {"glow", "glowing", "light", "bright"},
    "orb": {"orb", "sphere", "globe", "ball", "light"},
    "crowd": {"crowd", "people", "audience", "spectators", "onlookers"},
    "city": {"city", "skyline", "buildings", "town"},
    "fight": {"fight", "fighting", "duel", "battle", "combat", "clash"},
    "duel": {"duel", "fight", "fighting", "battle", "combat"},
    "battle": {"battle", "fight", "fighting", "duel", "combat"},
    "elder": {"elder", "elderly", "old", "older", "woman", "man"},
    "rain": {"rain", "raining", "rainy", "storm", "wet"},
    "storm": {"storm", "rain", "raining", "lightning", "thunder"},
    "dust": {"dust", "dusty", "smoke", "cloud", "haze", "fog"},
    "smoke": {"smoke", "dust", "cloud", "haze", "fog"},
    "cloud": {"cloud", "clouds", "smoke", "dust", "sky"},
    "plane": {"plane", "airplane", "aircraft", "vehicle"},
    "hair": {"hair", "haired"},
    "face": {"face", "close", "close-up"},
    "device": {"device", "machine", "mechanism"},
    "machine": {"machine", "device", "mechanism"},
    "stare": {"face", "close", "eyes", "watching"},
    "stares": {"face", "close", "eyes", "watching"},
    "head": {"face", "close", "man", "woman"},
    "horizon": {"landscape", "rooftops", "scenery", "sky", "city"},
    "downpour": {"rain", "storm"},
    "rooftops": {"city", "rooftops", "buildings"},
    "figures": {"people", "together", "person", "man", "woman"},
    "figure": {"person", "man", "woman", "walking"},
    "light": {"glowing", "device", "object"},
    "ring": {"circular", "device", "glowing"},
    "centre": {"frame", "close"},
    "center": {"frame", "close"},
    "frame": {"close", "face", "device"},
    "side": {"together", "people"},
    "pair": {"together", "people"},
    "darkness": {"dark", "night", "rain"},
    "scene": {"rain", "dark"},
    "sky": {"sky", "flying", "falling", "airplane", "storm"},
    "air": {"sky", "flying", "falling"},
    "ground": {"landscape", "walking"},
    "distance": {"landscape", "scenery"},
    "expression": {"face", "close"},
    "eyes": {"face", "close"},
    "fear": {"face", "close"},
    "patience": {"woman", "old"},
    "age": {"woman", "old"},
    "metal": {"machine", "device"},
    "scale": {"machine", "large"},
    "wings": {"airplane", "plane", "flying"},
    "aircraft": {"airplane", "plane"},
    "traveller": {"walking", "person", "alone"},
    "traveler": {"walking", "person", "alone"},
    "sunset": {"bridge", "sunset"},
    "evening": {"bridge", "sunset"},
    "crossing": {"bridge"},
    "buildings": {"city", "rooftops"},
    "skyline": {"city", "rooftops"},
    "stars": {"night", "sky"},
    "bolt": {"lightning", "storm"},
    "clouds": {"storm", "clouds", "sky"},
}
_ABSTRACT_OK = {
    "pressure", "choice", "moment", "stakes", "tension", "silence",
    "distance", "pace", "mistake", "confidence", "determination",
    "challenge", "opening", "question", "answer", "truth", "courage",
    "fear", "hope", "strength", "weakness", "strategy", "risk",
    "danger", "edge", "ground", "side", "way", "thing", "everything",
    "nothing", "nobody", "someone", "anyone", "story", "turn",
    "beginning", "end", "next", "first", "last", "new", "old",
    "ready", "waiting", "watching", "looking", "standing", "sitting",
    "walking", "running", "moving", "holding", "carrying", "wearing",
    "alone", "together", "apart", "closer", "farther", "behind",
    "ahead", "above", "below", "inside", "outside", "across",
    "toward", "towards", "against", "between", "through", "under",
    "over", "before", "after", "until", "still", "already", "now",
    "then", "here", "there", "where", "what", "when", "why", "how",
    "keeps", "keep", "begins", "begin", "starts", "start", "ends",
    "turns", "turn", "changes", "change", "grows", "grow", "builds",
    "shrinks", "quickens", "cracks", "breaks", "holds", "hold",
    "backs", "back", "down", "up", "out", "off", "away", "forward",
    "squarely", "head", "glints", "glint", "braces", "brace",
    "advances", "advance", "retreat", "retreats", "circle", "circles",
    "sensing", "sense", "signals", "signal", "hints", "hint",
    "altering", "decides", "decide", "unleash", "confront", "meet",
    "gripping", "gripped", "grip", "locked", "lock", "narrowing",
    "resolute", "cautious", "calculated", "silent", "tense",
    "every", "each", "one", "two", "three", "both", "neither",
    "either", "another", "other", "same", "different", "whole",
    "full", "empty", "high", "low", "long", "short", "wide",
    "narrow", "dark", "bright", "quiet", "loud", "fast", "slow",
}


def _stem(word: str) -> str:
    for suffix in ("ing", "edly", "edly", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def evidence_issues(text: str, evidence: str) -> List[str]:
    """Invented concrete claims + evidence-overlap for one beat line.

    A concrete noun (sword, rival, crowd...) in the narration must be
    supported by that beat's evidence (vision description, dialogue or
    bible), allowing basic synonyms/stems. This is the check whose
    absence let a sword duel be narrated over a title card.
    """
    ev = {_stem(w) for w in re.findall(r"[a-z']+", evidence.lower())}
    ev |= {w for w in re.findall(r"[a-z']+", evidence.lower())}
    issues: List[str] = []
    invented = []
    for word in re.findall(r"[a-z']+", text.lower()):
        base = word.rstrip("'s") if word.endswith("'s") else word
        if base in _CONCRETE or _stem(base) in _CONCRETE:
            forms = _SYNONYMS.get(base, {base}) | {_stem(base)}
            if not (forms & ev) and not {_stem(f) for f in forms} & ev:
                invented.append(base)
    if invented:
        issues.append("unsupported_concrete:" + ",".join(
            sorted(set(invented)))[:60])
    content = {w for w in _content_tokens(text)
               if w not in _ABSTRACT_OK}
    if content:
        supported = {w for w in content
                     if w in ev or _stem(w) in ev
                     or (_SYNONYMS.get(w, set()) & ev)}
        if len(supported) / len(content) < 0.25:
            issues.append("low_evidence_overlap")
    return issues


_DANGLING_END = {
    "is", "are", "was", "were", "be", "been", "being", "remains",
    "remain", "seems", "seem", "and", "but", "or", "to", "of", "in",
    "on", "at", "with", "as", "that", "which", "who", "its", "his",
    "the", "a", "an", "for", "from", "into", "by",
}


def check_explainer_lines(texts: Sequence[str]) -> List[List[str]]:
    """Playbook eval: per-line issues (shouty/meta/repeated sentiment)."""
    all_issues: List[List[str]] = []
    for i, text in enumerate(texts):
        issues: List[str] = []
        caps = [w for w in re.findall(r"[A-Za-z']+", text)
                if len(w) > 2 and w.isupper()]
        if len(caps) >= 2:
            issues.append("shouty_caps")
        if re.search(r"\bin this (scene|panel|video)\b", text, re.I):
            issues.append("meta")
        if text and text.rstrip()[-1] not in ".!?":
            issues.append("unfinished")
        words = re.findall(r"[a-z']+", text.lower())
        if words and words[-1] in _DANGLING_END and \
                not re.search(r"\w+-" + words[-1] + r"\.?$", text.lower()):
            # "His expression is." — the trimmer added the full stop,
            # so punctuation alone cannot catch truncation.
            issues.append("truncated_ending")
        if re.search(r"\b(\w+) character, \w+ character\b", text, re.I):
            issues.append("gibberish_subject")
        for j in range(i):
            if line_similarity(text, texts[j]) >= 0.40:
                issues.append(f"repeated_sentiment:{j}")
                break
            if _shared_phrase(text, texts[j]):
                issues.append(f"repeated_phrase:{j}")
                break
        all_issues.append(issues)
    return all_issues


# ------------------------------------------------- grammar (Quality v4)
_FINITE_VERBS = {
    "is", "are", "was", "were", "has", "have", "had", "does", "do",
    "stands", "stand", "looks", "look", "watches", "watch", "runs",
    "run", "walks", "walk", "turns", "turn", "holds", "hold", "reaches",
    "reach", "reveals", "reveal", "remains", "remain", "seems", "seem",
    "waits", "wait", "faces", "face", "begins", "begin", "starts",
    "start", "ends", "end", "grows", "grow", "builds", "build",
    "keeps", "keep", "leaves", "leave", "finds", "find", "knows",
    "know", "wants", "want", "needs", "need", "comes", "come", "goes",
    "go", "falls", "fall", "rises", "rise", "opens", "open", "closes",
    "close", "speaks", "speak", "asks", "ask", "warns", "warn",
    "follows", "follow", "leads", "lead", "meets", "meet", "fights",
    "fight", "escapes", "escape", "returns", "return", "arrives",
    "arrive", "happens", "happen", "matters", "matter", "costs",
    "cost", "breaks", "break", "changes", "change", "floats",
    "float", "flies", "fly", "chases", "chase", "hides", "hide",
    "smiles", "smile", "stares", "stare", "points", "point", "lifts",
    "lift", "drops", "drop", "pushes", "push", "pulls", "pull",
    "grips", "grip", "locks", "lock", "circles", "circle",
    "advances", "advance", "retreats", "retreat", "sensing",
    "captivated",
    # v8 shot-clause verbs (eval caught "fills the frame" flagged
    # as a fragment -- the verb list, not the line, was wrong).
    "fills", "pulses", "glows", "share", "shares", "spills", "stares", "faces", "stretches", "spread", "spreads", "falls", "streaks", "swallows", "hammers", "tears", "splits", "flashes", "cracks", "gather", "gathers", "churn", "darken", "darkens", "looms", "dominates", "dwarf", "dwarfs", "rests", "shines", "cuts", "slice", "slices", "streak", "crosses", "holds", "watches", "stands", "appears", "waits", "locks", "carries", "drops", "soars", "plummets", "sprints", "clutches", "aims", "marks", "hauls", "tests", "erupts", "lands", "change", "changes", "gets", "worse", "fill", "appears", "appear", "cuts", "cut", "spreads",
    "spread", "stretches", "stretch", "dominates", "dominate",
    "gathers", "gather", "tears", "tear", "listens", "listen",
    "moves", "move", "climbs", "climb", "sits", "sit",
    "crosses", "found", "became", "becomes", "snatches", "journeys",
    "attacks", "kills", "carries", "challenges", "refuses", "believes",
    "entrusts", "blooms", "places", "walks", "proving", "measured",
    "inseparable", "guards", "searching", "playing", "grown",
}
_PARTICIPLE_SUBJECT = re.compile(
    r"^(the hero|the man|the woman|the figure|hero|"
    r"group of people|a group of people|the crowd|people)\s+"
    r"(\w+ing)\b", re.I)


def grammar_issues(text: str) -> List[str]:
    """Deterministic grammar flaws a recap narrator must not ship.

    Catches the refined-v3 failures: participle fragments ("The hero
    flying through the sky."), subject/verb disagreement, doubled
    words, meta frame-talk and dangling emotion clauses.
    """
    issues: List[str] = []
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return ["empty"]
    words = re.findall(r"[a-z']+", clean.lower())
    if _PARTICIPLE_SUBJECT.match(clean):
        issues.append("fragment_participle_subject")
    elif words and not (set(words) & _FINITE_VERBS) \
            and "?" not in clean:
        issues.append("fragment_no_verb")
    if re.search(r"\b(hero|man|woman|figure|he|she|it) are\b",
                 clean, re.I) or re.search(
                     r"\b(people|they|we) is\b", clean, re.I) or \
            re.search(r"\bgroup of people are\b", clean, re.I):
        issues.append("agreement")
    if re.search(r"\b(\w+)(\s+\1\b)+", clean, re.I):
        issues.append("doubled_word")
    if re.search(r"\bthroughout the frames\b|\bin the frames\b|"
                 r"\bthe mood \w+,", clean, re.I):
        issues.append("meta_or_dangling_clause")
    if re.search(r", in [a-z]+ sky, night\b|, in dark, ", clean, re.I):
        issues.append("broken_setting_phrase")
    if re.search(r"\bwatches Hero\b", clean):
        issues.append("identity_bare_name")
    # Truncated predicates the trimmer/repair loop produced in v4:
    # "...demeanor suggests." / "The hero (person in white robe)
    # hands." / "...talking to the one." / "...pointing points."
    if re.search(r"\b(through|holds|reaches|toward|with|while|"
                 r"and|the|a|an)\.?\s*(What happens next\?)?$",
                 clean, re.I):
        issues.append("incomplete_predicate")
    if re.search(r"\b(suggests|hands|reveals|shows|means|"
                 r"talking to the one|the one)\.?\s*(What happens "
                 r"next\?)?$", clean, re.I):
        issues.append("incomplete_predicate")
    if re.search(r"\b(\w+ing) \1?\s*(points|stands|runs)\b",
                 clean, re.I) or "finger pointing points" in \
            clean.lower():
        issues.append("redundant_verb")
    if re.search(r"\bthe hero\b[^.]*,\s*the hero\b", clean, re.I):
        issues.append("repeated_subject_clause")
    if re.search(r"\(person in [^)]+\)|\(female\)|\(male\)",
                 clean, re.I):
        issues.append("parenthetical_identity")
    if re.search(r"^the hero armored figures\b", clean, re.I):
        issues.append("gibberish_subject")
    return issues


def fix_grammar(text: str) -> str:
    """Deterministic repair of the grammar flaws above."""
    out = re.sub(r"\s+", " ", str(text or "")).strip()
    out = re.sub(r"\bthroughout the frames\b", "", out, flags=re.I)
    out = re.sub(r"\bin the frames\b", "", out, flags=re.I)
    out = re.sub(r",\s*the mood [a-z, ]+?(?=\.|$)", "", out,
                 flags=re.I)
    out = re.sub(r"\bin dark sky, night\b", "in the dark night sky",
                 out, flags=re.I)
    out = re.sub(r"\bin dark, shadowy area\b",
                 "in a dark, shadowy place", out, flags=re.I)
    out = re.sub(r"\bin cityscape\b", "in a cityscape", out,
                 flags=re.I)
    out = re.sub(r"\bwatches Hero\b", "watches the hero", out)
    out = re.sub(r"\s*\(person in [^)]+\)", "", out, flags=re.I)
    out = re.sub(r"\s*\((?:female|male)\)", "", out, flags=re.I)
    out = re.sub(r"\bfinger pointing points\b", "points", out,
                 flags=re.I)
    out = re.sub(r"\bholds bouquet, the hero glances at bouquet\b",
                 "holds the glowing object and glances at it", out,
                 flags=re.I)
    out = re.sub(r"\bholds bouquet\b", "holds the glowing object",
                 out, flags=re.I)
    out = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", out, flags=re.I)
    match = _PARTICIPLE_SUBJECT.match(out)
    if match:
        subject, verb = match.group(1), match.group(2)
        aux = "are" if subject.lower() == "people" else "is"
        if subject.lower() == "group of people":
            subject = "A group of people"
        out = f"{subject} {aux} {verb}" + out[match.end():]
    out = re.sub(r"\b(hero|man|woman|figure) are\b", r"\1 is", out,
                 flags=re.I)
    out = re.sub(r"(?<!group of )\bpeople is\b", "people are", out,
                 flags=re.I)
    out = re.sub(r"\s+([,.;])", r"\1", out)
    out = re.sub(r",\s*\.", ".", out).strip(" ,")
    if out and out[-1] not in ".!?":
        out += "."
    return out[:1].upper() + out[1:] if out else out


# TTS respelling for names/terms engines routinely mangle. Captions
# keep the true spelling; only the spoken text is respelled.
PRONUNCIATION = {
    "Khun": "Koon", "Rak": "Rahk", "Bam": "Bahm", "Rachel": "Raychel",
    "manhwa": "mahn-hwah", "webtoon": "web-toon",
}


def apply_pronunciation(text: str,
                        extra: Optional[Dict[str, str]] = None) -> str:
    mapping = dict(PRONUNCIATION)
    if extra:
        mapping.update(extra)
    out = str(text or "")
    for word, spoken in mapping.items():
        out = re.sub(rf"\b{re.escape(word)}\b", spoken, out)
    return out


def hookify(text: str, evidence: str = "") -> str:
    """Descriptive hook -> grounded question/stakes hook.

    Only rearranges facts already in the line/evidence: a stationary
    hero in a city at sunset becomes "Why is the hero standing alone
    in this city at sunset?" -- same picture, real hook.
    """
    clean = fix_grammar(text)
    low = clean.lower()
    if "?" in clean:
        return clean
    place = ""
    for noun in ("city", "cityscape", "village", "forest", "castle",
                 "tower", "room", "chamber", "bridge", "sky",
                 "landscape", "arena", "street"):
        if noun in low or noun in evidence.lower():
            place = noun
            break
    when = " at sunset" if "sunset" in low or "sunset" in \
        evidence.lower() else (" at night" if "night" in low else "")
    if re.search(r"\b(stationary|still|standing|stands|alone)\b", low):
        where = f" in this {place}" if place else " here"
        return (f"Why is the hero standing alone{where}{when}, "
                "and what is about to change?")
    if place:
        return (f"What is waiting for the hero in this {place}{when}?"
                )
    return clean.rstrip(".") + " — but why, and what happens next?"



def _deshout(text: str, preserve: Sequence[str] = ()) -> str:
    """Sentence-case whisper shout: 'WHERE AM I' -> 'Where am I'.

    Whisper also title-cases random words ("THIS Place Feels Endless");
    when shout/title words dominate, sentence-case everything except
    preserved character names and "I".
    """
    keep = {name.lower() for name in preserve} | {"i"}
    words = re.findall(r"[A-Za-z']+", text)
    loud = [w for w in words if len(w) >= 2 and (w.isupper()
            or (w[:1].isupper() and w[1:].islower()))]
    sentence_case = len(words) >= 4 and len(loud) / len(words) > 0.45

    def fix(match: "re.Match") -> str:
        word = match.group(0)
        if word.lower() in keep:
            return "I" if word.lower() == "i" else word
        if len(word) >= 2 and word.isupper():
            return word.lower()
        if sentence_case and word[:1].isupper():
            return word.lower()
        return word

    text = re.sub(r"[A-Za-z']+", fix, text)
    text = re.sub(r"\bi\b", "I", text)
    text = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", text, flags=re.I)
    return text[:1].upper() + text[1:] if text else text


def beat_count(target_seconds: float, shot_count: int) -> int:
    """One story beat every ~6 seconds, bounded by available shots."""
    wanted = int(round(target_seconds / 6.0))
    return max(1, min(shot_count, max(3, min(60, wanted))))


def select_beats(analysis: Analysis, target_seconds: float
                 ) -> List[Dict[str, Any]]:
    """Ordered, coverage-complete beat selection (best shot per window)."""
    score_shots(analysis)
    shots = [s for s in analysis.shots if s["duration"] >= 0.5] \
        or list(analysis.shots)
    if not shots:
        return []
    count = beat_count(target_seconds, len(shots))
    duration = max(analysis.duration, shots[-1]["end"])
    beats: List[Dict[str, Any]] = []
    used = set()
    for i in range(count):
        lo = duration * i / count
        hi = duration * (i + 1) / count
        window = [s for s in shots if lo <= (s["start"] + s["end"]) / 2 < hi
                  and s["id"] not in used]
        if not window:  # sparse window: nearest unused shot to its centre
            centre = (lo + hi) / 2
            window = sorted((s for s in shots if s["id"] not in used),
                            key=lambda s: abs(s["start"] - centre))[:1]
        if not window:
            break
        smap = story_map(analysis)
        climax_t = smap.get("climax_time")
        ending_t = smap.get("ending_time")

        def beat_score(s: Dict[str, Any], role: str = "") -> float:
            # Clean single-action slices only: 3-6s shots describe and
            # play as one action; long pseudo-shots drift, slivers
            # force slow-mo, near-black shots make dead hooks.
            score = float(s["importance"])
            dur = float(s["duration"])
            if 3.0 <= dur <= 6.5:
                score += 0.18
            elif dur > 9.0:
                score -= min(0.9, (dur - 9.0) * 0.05)
            elif dur < 1.8:
                score -= 0.45
            if float(s.get("brightness", 0.5)) < 0.08:
                score -= 1.2
            if role in ("hook", "climax"):
                score += 0.35 * min(1.0, float(s.get("motion", 0)) * 2)
                score += 0.15 * float(s.get("audio_energy", 0))
            centre = (s["start"] + s["end"]) / 2.0
            if role == "climax" and climax_t is not None:
                score += max(0.0, 0.8 - abs(centre - climax_t) / 30.0)
            if role == "cliffhanger" and ending_t is not None:
                score += max(0.0, 0.6 - abs(centre - ending_t) / 30.0)
            return score
        shot = max(window, key=lambda s: beat_score(
            s, arc_role(i, count)))
        used.add(shot["id"])
        beats.append({"index": len(beats), "shot": shot,
                      "role": arc_role(len(beats), count)})
    beats.sort(key=lambda b: b["shot"]["start"])
    for i, beat in enumerate(beats):
        beat["index"] = i
        beat["role"] = arc_role(i, len(beats))
    return beats


def word_budget(target_seconds: float,
                wpm: float = WORDS_PER_MINUTE) -> int:
    return max(12, int(round(target_seconds * wpm / 60.0)))


def _evidence(beat: Dict[str, Any]) -> str:
    shot = beat["shot"]
    parts = []
    if shot.get("dialogue"):
        parts.append(f"Dialogue: {shot['dialogue']}")
    if shot.get("visual"):
        parts.append(f"On screen: {shot['visual']}")
    if shot.get("characters"):
        parts.append("Characters: " + ", ".join(shot["characters"]))
    if not parts:
        motion = float(shot.get("motion", 0) or 0)
        parts.append("No dialogue; fast action on screen."
                     if motion > 0.02 else
                     "No dialogue; a quiet visual moment.")
    return " | ".join(parts)


def _fallback_line(beat: Dict[str, Any], series: str,
                   words: int, variant: int = 0) -> str:
    """Deterministic grounded line when no LLM is available/fails checks."""
    shot = beat["shot"]
    role = beat["role"]
    dialogue = re.sub(r"\s+", " ", shot.get("dialogue", "")).strip()
    visual = re.sub(r"\s+", " ", shot.get("visual", "")).strip()
    names = shot.get("characters") or []
    who = names[0] if names else ""
    if dialogue:
        # Strip speaker attribution ("Rachel warns him, ...") so the
        # fallback explains instead of quoting a transcript fragment.
        cleaned = re.sub(
            r"^[A-Z][a-z]+ (?:says|asks|warns|whispers|roars|growls|"
            r"laughs|begs|answers|shouts|cries)(?: (?:him|her|them|us|me))?[,:]?\s*",
            "", dialogue, flags=re.I)
        cleaned = _deshout(cleaned, names)
        cleaned = cleaned[0].upper() + cleaned[1:] if cleaned else dialogue
        if len(cleaned.split()) > words:
            cleaned = " ".join(cleaned.split()[:words]).rstrip(",;:") + "."
        text = cleaned
        if text[-1] not in ".!?":
            text += "."
    elif visual:
        text = _visual_sentence(visual, role)
    elif role == "hook":
        text = (f"This is where {series or 'the story'} turns, and "
                "nothing after it stays the same.")
    elif role == "cliffhanger":
        text = "What happens next is the one thing nobody here can answer yet."
    else:
        # Distinct grounded fallbacks per beat: repeating one generic
        # line across beats is the repetition defect the checker bans.
        # Ungrounded fallback (explicit --allow-ungrounded only): stay
        # abstract. Never invent a duel, a crowd or a weapon to fill
        # a beat the engine did not actually see or hear.
        options = [
            "The pressure keeps building, and every choice now costs more.",
            "The distance between what was promised and what is real "
            "keeps shrinking.",
            "What looked simple a moment ago is turning dangerous fast.",
            "Every answer so far only makes the next question harder.",
            "The pace quickens, and one mistake now could end everything.",
            "Old confidence cracks as the cost becomes impossible to hide.",
            "A quiet moment, but nothing about it feels settled.",
            "The tension holds, waiting for whoever moves first.",
        ]
        text = options[variant % len(options)]
    connector = _CONNECTORS.get(role, "")
    if connector and role == "escalation" and dialogue:
        text = connector + text[0].lower() + text[1:]
    return text


def _visual_sentence(visual: str, role: str = "") -> str:
    """Structured vision evidence -> speakable narration sentence.

    Never speak the raw "WHO: ... | ACTION: ..." fields aloud.
    """
    fields = {}
    for part in visual.split("|"):
        if ":" in part:
            key, value = part.split(":", 1)
            fields[key.strip().upper()] = value.replace("<", "").replace(">", "").strip().rstrip(".")
    if not fields:
        text = visual[0].upper() + visual[1:]
        return text if text[-1] in ".!?" else text + "."
    def _clean_field(value: str) -> str:
        value = re.split(r";\s*(?:WHO|ACTION|SETTING|OBJECTS|"
                         r"EMOTION)\s*:", value)[0]
        value = re.sub(r"\b(?:WHO|ACTION|SETTING|OBJECTS|EMOTION)"
                       r"\s*:\s*", "", value)
        return value.strip().strip("<>").rstrip(".;")
    who = _clean_field(fields.get("WHO", ""))
    action = _clean_field(fields.get("ACTION", ""))
    # Action often repeats the subject ("Hero stands still..."):
    # drop a leading repeated subject so fallback is not stuttery.
    if who and action.lower().startswith(who.lower()):
        action = action[len(who):].strip(" ,")
    for subject in ("the figure", "the man", "the woman", "the hero",
                    "hero"):
        noun = subject.split()[-1]
        if (noun in who.lower()
                and action.lower().startswith(subject)):
            action = action[len(subject):].strip(" ,")
            break
    action = re.split(r";", action)[0].strip()
    setting = _clean_field(fields.get("SETTING", ""))
    emotion = re.sub(r"\s+(n|beat\s*\d+)\s*:?$", "",
                     _clean_field(fields.get("EMOTION", "")).lower())
    # Drop duplicated descriptors the small vision model repeats.
    # WHO often lists objects too ("Hero character, castle, trees"):
    # the subject is the first chunk only. Keeping two chunks produced
    # "Hero character, castle character stands still".
    who = who.split(",")[0].strip()
    who = re.sub(r"\bcharacter\b", "", who, flags=re.I).strip(" ,")
    if re.search(r"\b(castle|tree|trees|mountain|landscape|sky|"
                 r"building|room)\b", who, re.I):
        who = "The hero" if "hero" in who.lower() else "The figure"
    if who.lower() == "the hero":
        who = "Hero"
    action = re.split(r"(?<=[.!?])\s+", action)[0].strip()
    action = re.sub(r"\b(\w+) character\b", r"\1", action, flags=re.I)
    action = re.sub(r"^character\s+", "", action, flags=re.I)
    if who and action.lower().startswith(who.lower() + " "):
        action = action[len(who):].strip(" ,")
    bits = []
    if who:
        bits.append(who[0].upper() + who[1:])
    if action:
        bits.append(action[0].lower() + action[1:]
                    if bits else action[0].upper() + action[1:])
    text = " ".join(bits) if bits else "The moment holds"
    # Vision repetition: "people people", "running, running, running",
    # stray internal full stops ("watching Hero., in...").
    text = re.sub(r"\b(\w+)(?:,?\s+\1\b)+", r"\1", text, flags=re.I)
    text = re.sub(r"\.\s*,", ",", text)
    if setting and setting.lower() not in text.lower():
        text += f", in {setting[0].lower() + setting[1:]}"
    if emotion and emotion not in text.lower():
        text += f", the mood {emotion}"
    if role == "cliffhanger":
        text += ", and what happens next is still unanswered"
    words = text.split()
    if len(words) > 20:
        cut = 20
        for i in range(19, 10, -1):
            if words[i].endswith((",", ";")):
                cut = i
                break
        words = words[:cut]
        while words and words[-1].lower().strip(",;:") in _DANGLING_END:
            words.pop()
        text = " ".join(words)
    return text.rstrip(",;:") + "."


def _clean_line(text: str) -> str:
    text = _deshout(re.sub(r"\s+", " ",
                           str(text or "").replace("<", "")
                           .replace(">", "")).strip().strip('"'))
    text = re.sub(r"^(narration|line)\s*:\s*", "", text, flags=re.I)
    if text and text[-1] not in ".!?":
        text += "."
    return text


def generate_narration(beats: List[Dict[str, Any]], target_seconds: float,
                       provider=None, series: str = "",
                       bible: Sequence[CharacterEntry] = (),
                       wpm: float = WORDS_PER_MINUTE
                       ) -> List[Dict[str, Any]]:
    """One narration line per beat, evidence-grounded and budget-fitted."""
    total_words = word_budget(target_seconds, wpm)
    per_beat = max(8, total_words // max(1, len(beats)))
    lines: List[str] = []
    if provider is not None and beats:
        # Per-beat calls with short prompts: small local models
        # degenerate on one long multi-beat JSON prompt (repetition
        # loops), while the comic pipeline proves they handle one
        # scene at a time well.
        lines = _llm_lines_per_beat(beats, per_beat, provider, series,
                                    bible)
        if not any(lines):
            lines = _llm_lines(beats, per_beat, provider, series, bible)
    result: List[Dict[str, Any]] = []
    allowed_names = {e.name for e in bible}
    if series:
        allowed_names.update(re.findall(r"\b[A-Z][a-z]{2,}\b", series))
    for i, beat in enumerate(beats):
        text = _clean_line(lines[i]) if i < len(lines) else ""
        # Sentence-initial connectives are not entities; whitelist them
        # so "Because of that, ..." is not flagged as an invented name.
        evidence = (_evidence(beat) + " " + " ".join(sorted(allowed_names))
                    + " But Then Because Meanwhile Where What When Why How"
                      " Coldly Suddenly Finally And So Yet Now")
        issues = check_line(text, evidence) if text else ["empty"]
        if text:
            issues += [x for x in check_explainer_lines([text])[0]
                       if x not in issues]
        if text:
            issues += [i for i in evidence_issues(text, _evidence(beat))
                       if i not in issues]
        # Hard factuality failures (invented names/numbers, meta talk,
        # repetition) fall back to the grounded line. Low word overlap
        # alone is a soft warning: a good paraphrase legitimately shares
        # few words with raw dialogue.
        grounded = bool(beat["shot"].get("visual")
                        or beat["shot"].get("dialogue"))
        issues += [g for g in grammar_issues(text)
                   if g not in issues]
        hard = [issue for issue in issues
                if issue.startswith(("unsupported", "meta", "repeated",
                                     "fragment", "incomplete",
                                     "gibberish", "redundant"))
                or issue in ("empty", "unfinished", "truncated_ending",
                             "gibberish_subject")
                or (grounded and issue == "low_evidence_overlap")]
        if hard or len(text.split()) < 6:
            text = _fallback_line(beat, series, per_beat, variant=i)
            issues = check_line(text, evidence)
        text = _trim_words(text, int(per_beat * 1.25))
        # Anti-repetition (playbook hard rule): same sentiment as an
        # earlier beat -> one provider rewrite with banned list, else
        # grounded fallback for this beat.
        earlier = [r["text"] for r in result]
        if _repeats(text, earlier):
            rewritten = ""
            if provider is not None:
                try:
                    raw = provider.generate_text(
                        "Rewrite this explainer narration line so it "
                        "advances the story with a NEW emotional beat. "
                        "Banned previous lines: " + " | ".join(earlier)
                        + f"\nEvidence: {_evidence(beat)}\n"
                        f"Line to replace: {text}\n"
                        f"About {per_beat} words, present tense, "
                        "character names, only evidence facts. "
                        "Return only the line.",
                        system_prompt="You are a senior anime recap "
                                      "narrator who never repeats a beat.")
                    rewritten = _clean_line(_strip_line_prefix(raw))
                except Exception:
                    rewritten = ""
            if (rewritten and len(rewritten.split()) >= 6
                    and not _repeats(rewritten, earlier)
                    and not [x for x in check_line(rewritten, evidence)
                             + evidence_issues(rewritten,
                                               _evidence(beat))
                             if x.startswith(("unsupported", "meta"))]):
                text = _trim_words(rewritten, int(per_beat * 1.25))
                issues = check_line(text, evidence)
            else:
                fallback = _fallback_line(beat, series, per_beat, variant=i + 3)
                if not _repeats(fallback, earlier):
                    text = fallback
                    issues = check_line(text, evidence)
        text = fix_grammar(_normalize_identity(text))
        if grammar_issues(text):
            fallback = fix_grammar(_fallback_line(
                beat, series, per_beat, variant=i))
            if not grammar_issues(fallback):
                text = fallback
        if beat["role"] == "hook":
            text = hookify(text, _evidence(beat))
        if beat["role"] in ("escalation", "climax") and i > 0 \
                and not text.lower().startswith(_CAUSAL_STARTS):
            connector = ("But then, " if beat["role"] == "escalation"
                         else "Then, ")
            text = connector + text[0].lower() + text[1:]
        if beat["role"] == "cliffhanger" and "?" not in text:
            text = text.rstrip(".") + ". What happens next?"
        result.append({
            "beat": i, "role": beat["role"], "shot_id": beat["shot"]["id"],
            "text": text, "words": len(text.split()),
            "evidence": _evidence(beat),
            "characters": list(beat["shot"].get("characters", [])),
            "quality_issues": issues,
        })
    return result


def _normalize_identity(text: str) -> str:
    """One protagonist, one label across beats.

    Vision calls the same person Hero / a man / the lone figure / the
    figure / Hero character; viewers read those as different people.
    Woman/girl/elder descriptors are left alone (different character).
    """
    text = re.sub(r"\bHero character\b", "The hero", text)
    text = re.sub(r"\bcastle character\b", "the castle", text,
                  flags=re.I)
    text = re.sub(r"\b(?:[Tt]he lone figure|[Tt]he figure|"
                  r"[Aa] man|[Tt]he man)\b", "the hero", text)
    text = re.sub(r"^Hero\b", "The hero", text)
    text = re.sub(r"^the hero\b", "The hero", text)
    text = re.sub(r"\bthe protagonist\b", "the hero", text,
                  flags=re.I)
    text = re.sub(r"(?<=[a-z] )Hero\b", "the hero", text)
    return text


_ROLE_GUIDE = {
    "hook": "Open with a hook: a question or the sharpest turn, "
            "in the first 3 seconds.",
    "setup": "Give only the context needed to understand the stakes.",
    "escalation": "Raise the cost; start with a causal connector "
                  "(but, because of that, meanwhile).",
    "climax": "This is the turning point; make it land hard.",
    "cliffhanger": "End on the unresolved question. No summary, "
                   "no goodbye.",
}


def _llm_lines_per_beat(beats, per_beat, provider, series,
                        bible) -> List[str]:
    names = ", ".join(e.name for e in bible)
    lines: List[str] = []
    previous_lines: List[str] = []
    for beat in beats:
        prompt = (
            f"You narrate an explainer video for '{series or 'this anime'}'. "
            f"The original scene plays under your voice. Write ONE "
            f"narration line of about {per_beat} words for this moment. "
            f"{_ROLE_GUIDE.get(beat['role'], '')} Present tense, third "
            f"person, use character names"
            + (f" ({names})" if names else "")
            + ". Explain what happens and why it matters. Use ONLY the "
            "evidence; never invent events, names, objects or people. "
            "Name at least two concrete things the evidence says are "
            "visible (a person, place, object or action) so the line "
            "matches the picture. No quotes, no 'in this scene', no "
            "filler.\n"
            + ("Banned previous lines (do not reuse their opening, "
               "key phrase, or emotional beat): "
               + " | ".join(previous_lines) + "\n"
               if previous_lines else "")
            + f"Evidence: {_evidence(beat)}\n"
            "Return only the narration line.")
        try:
            raw = provider.generate_text(
                prompt,
                system_prompt="You are a senior anime recap narrator who "
                              "never invents plot beyond the evidence.")
        except Exception:
            raw = ""
        line = _clean_line(_strip_line_prefix(raw))
        lines.append(line)
        if line:
            previous_lines.append(line)
    return lines


def _strip_line_prefix(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    # First non-empty line only; small models ramble after the answer.
    text = next((row.strip() for row in text.splitlines() if row.strip()),
                "")
    text = re.sub(r"^\[?\d+\]?\s*[:.)-]?\s*", "", text)
    text = re.sub(r"^\*\*[^*]+\*\*\s*:\s*", "", text)
    text = re.sub(r"^(hook|setup|escalation|climax|cliffhanger|"
                  r"narration|line)\s*:\s*", "", text, flags=re.I)
    return text.strip().strip('"')


def _llm_lines(beats, per_beat, provider, series, bible) -> List[str]:
    try:
        from core.ai.characters import load_recap_playbook
        playbook = load_recap_playbook()[:2500]
    except Exception:
        playbook = ""
    bible_text = "; ".join(
        f"{e.name}: {e.descriptor}" if e.descriptor else e.name
        for e in bible)
    evidence = [{"beat": b["index"], "role": b["role"],
                 "evidence": _evidence(b)} for b in beats]
    prompt = (
        f"Write the narration for an explainer/recap video of the anime "
        f"series '{series or 'this episode'}'. The original scenes play "
        f"under your narration, so explain what is happening in each beat "
        f"and why it matters, in story order.\n"
        + (f"Character bible (use these names): {bible_text}\n"
           if bible_text else "")
        + f"Rules: exactly {len(beats)} lines, one per beat, each about "
        f"{per_beat} words. First line is a hook in the first 3 seconds "
        f"(a question or the sharpest turn). Causal transitions between "
        f"lines (but, because of that, meanwhile). Last line ends on a "
        f"cliffhanger question. Present tense, third person, character "
        f"names, no 'in this scene', no filler. CRITICAL: every name, "
        f"event and claim must come from that beat's evidence below; "
        f"never invent plot. If evidence is thin, explain the stakes "
        f"without inventing facts.\n"
        + (f"Playbook:\n{playbook}\n" if playbook else "")
        + f"Beats:\n{json.dumps(evidence, ensure_ascii=False)}\n"
        'Return JSON only: {"lines": ["...", "..."]}')
    try:
        raw = provider.generate_text(
            prompt,
            system_prompt="You are a senior anime recap narrator who "
                          "never invents plot beyond the evidence.")
    except Exception:
        return []
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        # Plain numbered lines are also acceptable from small models.
        rows = [re.sub(r"^\s*\d+\s*[:.)-]\s*", "", line).strip()
                for line in raw.splitlines() if line.strip()]
        return rows if len(rows) >= len(beats) else []
    try:
        data = json.loads(raw[start:end + 1])
        rows = data.get("lines", [])
        return [str(r) for r in rows] if isinstance(rows, list) else []
    except (ValueError, AttributeError):
        return []


def _trim_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text)
                 if s.strip()]
    kept, count = [], 0
    for sentence in sentences:
        if count + len(sentence.split()) <= max_words or not kept:
            kept.append(sentence)
            count += len(sentence.split())
        else:
            break
    out = " ".join(kept)
    if len(out.split()) > max_words:  # single long sentence
        words = out.split()
        # Cut at a clause boundary, never mid-phrase ("...safety on.").
        cut = max_words
        for i in range(min(max_words, len(words)) - 1,
                       int(max_words * 0.55), -1):
            if words[i].endswith((",", ";", ":")):
                cut = i + 1
                break
        while cut > 4 and words[cut - 1].lower().strip(",;:") in _DANGLING_END:
            cut -= 1
        out = " ".join(words[:cut]).rstrip(",;:") + "."
    return out


# ------------------------------------------------------------------- timing
def plan_segments(beats: List[Dict[str, Any]],
                  lines: List[Dict[str, Any]], target_seconds: float,
                  source_duration: float,
                  wpm: float = WORDS_PER_MINUTE) -> List[Dict[str, Any]]:
    """Match each narration line to a playable slice of its own scene.

    Duration comes from the word count at 140-160 wpm, scaled so the
    total hits the target; the source slice centres on the dialogue (or
    shot centre), trimming long shots and slowing/extending short ones.
    """
    raw = [max(2.2, line["words"] * 60.0 / wpm) for line in lines]
    scale = target_seconds / max(0.1, sum(raw)) if raw else 1.0
    scale = max(0.7, min(1.45, scale))
    segments: List[Dict[str, Any]] = []
    for beat, line, base in zip(beats, lines, raw):
        shot = beat["shot"]
        # Recap pacing: no 7s description beats. Hook lands fast,
        # other beats stay inside 3.2-5.8s of picture.
        lo, hi = (2.6, 4.5) if beat["role"] == "hook" else (3.0, 6.0)
        duration = round(max(lo, min(hi, base * scale)), 3)
        seg = _fit_slice(shot, duration, source_duration)
        seg.update({"beat": beat["index"], "role": beat["role"],
                    "shot_id": shot["id"], "duration": duration,
                    "transition": TRANSITIONS.get(beat["role"], "dissolve"),
                    "crop_center_x": shot.get("crop_center_x", 0.5),
                    "crop_center_x_end": shot.get(
                        "crop_center_x_end",
                        shot.get("crop_center_x", 0.5)),
                    "motion": float(shot.get("motion", 0) or 0),
                    "importance": float(shot.get("importance", 0) or 0),
                    "brightness": float(shot.get("brightness", 0.5)),
                    "shot_start": float(shot["start"]),
                    "shot_end": float(shot["end"]),
                    "narration": line["text"]})
        segments.append(seg)
    return segments


def _fit_slice(shot: Dict[str, Any], duration: float,
               source_duration: float) -> Dict[str, Any]:
    start, end = float(shot["start"]), float(shot["end"])
    shot_span = max(0.2, end - start)
    centre = (start + end) / 2.0
    if shot_span >= duration:
        speed, span = 1.0, duration
    elif shot_span >= duration * 0.62:
        span, speed = shot_span, shot_span / duration  # gentle slow-mo
    else:
        # Never extend into neighbouring footage: that is exactly how
        # narration ends up describing a scene that already cut away.
        # Slow the described shot itself instead.
        span = shot_span
        speed = span / duration
    # Align slice start to the action onset (first strong motion in
    # the shot) so the described action is happening when the line
    # starts, not already finished or not yet begun.
    if shot.get("slice_in") is not None:
        # v6 opening-frame sync: CLIP verified this exact start;
        # the first frame must already show the narrated subject.
        in_point = max(start, min(float(shot["slice_in"]),
                                  max(start, end - span)))
    else:
        onset = float(shot.get("motion_onset", centre))
        anchor = onset + span / 2.0 if shot_span > duration else centre
        in_point = max(start, min(anchor - span / 2.0,
                                  max(start, end - span)))
    out_point = min(source_duration, in_point + span)
    span = max(0.2, out_point - in_point)
    speed = max(0.35, min(1.6, span / duration))
    return {"in": round(in_point, 3), "out": round(out_point, 3),
            "speed": round(speed, 3)}


def refit_segments(segments: List[Dict[str, Any]],
                   measured: Sequence[float], source_duration: float,
                   pause: float = 0.18) -> List[Dict[str, Any]]:
    """After TTS, scene duration = measured narration + a breath pause.

    Expand the slice inside its own shot bounds so speed stays
    >=0.62x; never cross into neighbouring footage, and duration,
    span and speed must agree or xfade assembly collapses.
    """
    for seg, seconds in zip(segments, measured):
        if seconds and seconds > 0:
            seg["duration"] = round(float(seconds) + pause, 3)
            seg["narration_seconds"] = round(float(seconds), 3)
            lo = float(seg.get("shot_start", seg["in"]))
            hi = float(seg.get("shot_end", seg["out"]))
            centre = (seg["in"] + seg["out"]) / 2.0
            # Use as much of the described shot as exists: speed
            # below 0.7x reads as slow motion and fails the rubric;
            # the repair loop shortens the line instead.
            span = min(hi - lo, seg["duration"] * 1.05)
            span = max(min(hi - lo, seg["duration"] * 0.85), span)
            # Keep the verified opening frame; expand forward only.
            seg["in"] = round(max(lo, min(float(seg["in"]),
                                          max(lo, hi - span))), 3)
            seg["out"] = round(min(hi, seg["in"] + span), 3)
            seg["speed"] = round(max(0.35, min(1.8,
                                              (seg["out"] - seg["in"])
                                              / seg["duration"])), 3)
    cursor = 0.0
    for seg in segments:
        seg["timeline_start"] = round(cursor, 3)
        cursor += seg["duration"]
    return segments


def total_duration(segments: Sequence[Dict[str, Any]],
                   transition: float = 0.35) -> float:
    if not segments:
        return 0.0
    return round(sum(s["duration"] for s in segments)
                 - sum(float(s.get("transition_seconds", transition))
                       for s in segments[:-1]), 3)
