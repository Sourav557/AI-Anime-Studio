"""Character bible: names for narration.

Vision models see pixels, not identity: a blonde girl in one panel is
only "Rachel" if something tells the pipeline so. Names come from a
user-supplied bible (``--characters "Rachel: blonde girl; Rak: giant
crocodile-like warrior"``), from dialogue/OCR text, or not at all -- in
which case narration must use a specific descriptor, never bare
"a character".
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

_STOP = {
    "the", "a", "an", "with", "and", "of", "in", "on", "is", "are",
    "boy", "girl", "man", "woman", "character", "young", "old",
    "haired", "hair", "eyes", "eye", "wearing", "who", "that",
    "light", "dark", "golden", "sharp", "giant", "long", "short",
    "like", "with", "from", "that", "this", "very", "more", "warrior",
}


@dataclass
class CharacterEntry:
    name: str
    descriptor: str = ""
    aliases: List[str] = field(default_factory=list)

    def keywords(self) -> set:
        words = re.findall(r"[a-z]+", self.descriptor.lower())
        return {w for w in words if w not in _STOP and len(w) > 2}

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "descriptor": self.descriptor,
                "aliases": self.aliases}


def parse_character_bible(spec: str) -> List[CharacterEntry]:
    """Parse 'Bam: brown-haired boy; Rachel: blonde girl' into entries."""
    entries: List[CharacterEntry] = []
    for part in re.split(r"[;\n]+", spec or ""):
        part = part.strip().strip(",")
        if not part:
            continue
        if ":" in part:
            name, descriptor = part.split(":", 1)
        elif " - " in part:
            name, descriptor = part.split(" - ", 1)
        else:
            name, descriptor = part, ""
        name = name.strip()
        if name:
            entries.append(CharacterEntry(
                name=name, descriptor=descriptor.strip()))
    return entries


def entries_from_project(project) -> List[CharacterEntry]:
    bible = project.settings.get("story_bible") or {}
    raw = bible.get("characters") or project.cast or []
    entries = []
    for item in raw:
        if isinstance(item, dict) and item.get("name"):
            entries.append(CharacterEntry(
                name=str(item["name"]),
                descriptor=str(item.get("descriptor", "")),
                aliases=list(item.get("aliases", []))))
        elif isinstance(item, str) and item.strip():
            entries.extend(parse_character_bible(item))
    return entries


def apply_character_bible(project, series: str = "",
                          spec: str = "") -> List[CharacterEntry]:
    """Store series + characters on the project (settings + cast)."""
    entries = parse_character_bible(spec) if spec else \
        entries_from_project(project)
    if series:
        project.settings["series"] = series
    bible = dict(project.settings.get("story_bible") or {})
    if entries:
        bible["characters"] = [e.to_dict() for e in entries]
        project.cast = [e.name for e in entries]
    if series:
        bible["series"] = series
        bible.setdefault("premise", series)
    project.settings["story_bible"] = bible
    return entries


def match_character(text: str,
                    entries: List[CharacterEntry]) -> Optional[CharacterEntry]:
    """Best bible match for an analysis/dialogue text, or None.

    Exact name/alias mention wins; otherwise descriptor-keyword overlap
    (needs >=2 keywords, or 1 distinctive keyword of length >=6).
    """
    low = (text or "").lower()
    if not low or not entries:
        return None
    for entry in entries:
        for label in [entry.name] + entry.aliases:
            if label and re.search(rf"\b{re.escape(label.lower())}\b", low):
                return entry
    # A keyword unique to one bible entry (blue, blonde, crocodile)
    # is distinctive enough on its own.
    keyword_owners: Dict[str, int] = {}
    for entry in entries:
        for kw in entry.keywords():
            keyword_owners[kw] = keyword_owners.get(kw, 0) + 1
    colors = {"blue", "blonde", "orange", "green", "purple", "red",
              "black", "white", "pink", "silver", "brown", "yellow"}
    best, best_score = None, 0
    for entry in entries:
        hits = []
        for kw in entry.keywords():
            if kw in colors:
                # A blue sky is not blue hair: colors must describe
                # hair/eyes/skin nearby.
                if re.search(rf"\b{kw}\b[^.]{{0,25}}\b(hair|eyes|skin)\b",
                             low) or re.search(
                        rf"\b(hair|eyes|skin)\b[^.]{{0,25}}\b{kw}\b", low):
                    hits.append(kw)
            elif re.search(rf"\b{re.escape(kw)}", low):
                hits.append(kw)
        score = len(hits)
        distinctive = any(keyword_owners.get(kw, 0) == 1 for kw in hits)
        if score > best_score and (score >= 2 or distinctive):
            best, best_score = entry, score
    return best


def extract_names_from_text(text: str,
                            entries: List[CharacterEntry]) -> List[str]:
    """Known names actually mentioned in dialogue/OCR text."""
    low = (text or "").lower()
    return [e.name for e in entries
            if re.search(rf"\b{re.escape(e.name.lower())}\b", low)]


_GENERIC_RE = re.compile(
    r"\b(?:a|the|this|that)\s+(?:young\s+|mysterious\s+)?character\b",
    re.IGNORECASE)


def fix_generic_character(text: str, seg, entries: List[CharacterEntry],
                          descriptor: str = "") -> str:
    """Replace bare 'a/the character' with a name or specific descriptor."""
    if not _GENERIC_RE.search(text or ""):
        return text
    match = match_character(
        f"{getattr(seg, 'analysis', '')} {text}", entries)
    if match:
        replacement = match.name
    elif descriptor:
        replacement = descriptor
    else:
        # Derive a descriptor from the analysis itself.
        m = re.search(
            r"character with ([^,.]{3,40})", getattr(seg, "analysis", ""),
            re.IGNORECASE)
        replacement = (f"the {m.group(1).strip()} figure" if m
                       else "the figure on screen")
    fixed = _GENERIC_RE.sub(replacement, text)
    # Possessive: "Rachel's" stays correct; "the figure on screen's" ok.
    fixed = fixed[0].upper() + fixed[1:] if fixed else fixed
    return fixed


def descriptor_from_analysis(seg) -> str:
    """Specific descriptor for an unnamed person, from the analysis."""
    analysis = getattr(seg, "analysis", "") or ""
    m = re.search(r"character with ([^,.]{3,40})", analysis, re.I)
    if m:
        return f"the {m.group(1).strip()} figure"
    if re.search(r"green skin", analysis, re.I):
        return "the green-skinned girl"
    if re.search(r"\bsword\b", analysis, re.I):
        return "the swordsman"
    if re.search(r"\bfangs?\b|\bgrin\b", analysis, re.I):
        return "the grinning figure in the dark"
    return "the figure on screen"


def wrong_names(text: str, entries: List[CharacterEntry],
                allowed: List[str]) -> List[str]:
    """Bible names used in narration that do not belong in this panel."""
    return [name for name in extract_names_from_text(text, entries)
            if name not in allowed]


def load_recap_playbook() -> str:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "recap_playbook.md")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def arc_role(index: int, total: int) -> str:
    """Story-arc position of a segment for the narration prompt."""
    if total <= 1:
        return "hook+cliffhanger"
    if index == 0:
        return "hook"
    if index == total - 1:
        return "cliffhanger"
    if index < max(2, total // 3):
        return "setup"
    return "escalation"


_NONSTORY_MARKERS = (
    "title card", "credit page", "credit card", "preorder", "pre-order",
    "volume 1 now available", "cover art", "book cover", "the cover of",
    "title is written", "written in a bold", "does not depict",
    "no visual content", "creator of the story",
)


def is_nonstory_segment(seg) -> bool:
    """Title/credit/cover/ad panels that must not be narrated as plot."""
    analysis = (getattr(seg, "analysis", "") or "").lower()
    return any(marker in analysis for marker in _NONSTORY_MARKERS)


def drop_nonstory_segments(project) -> int:
    """Remove title/credit/cover segments; return how many dropped."""
    kept = [s for s in project.segments if not is_nonstory_segment(s)]
    dropped = len(project.segments) - len(kept)
    if dropped and kept:
        project.segments = kept
    return dropped
