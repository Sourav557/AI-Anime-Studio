"""Narration quality and factuality gate for continuous recap lines."""
from __future__ import annotations

import re
from typing import List

META = {
    "timeline", "scene one", "scene two", "no summary", "no named",
    "this scene", "the scene", "story brief", "json", "as an ai",
    "inventing", "not present in the source", "clean this up",
    "transcript", "source material", "cannot determine",
}


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def check_line(text: str, evidence: str) -> List[str]:
    issues = []
    words = _words(text)
    if len(words) < 8:
        issues.append("too_short")
    if text.rstrip()[-1:] not in ".!?":
        issues.append("unfinished")
    lowered = text.lower()
    for phrase in META:
        if phrase in lowered:
            issues.append(f"meta:{phrase}")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if len(sentences) > 1 and len(set(sentences)) < len(sentences):
        issues.append("repeated_sentence")
    evidence_words = set(_words(evidence))
    if evidence_words:
        overlap = len(set(words) & evidence_words) / max(1, len(set(words)))
        if overlap < 0.18:
            issues.append("low_evidence_overlap")
    evidence_names = set(re.findall(r"\b[A-Z][a-z]{2,}\b", evidence))
    # Sentence-initial words are capitalized by grammar, not because
    # they are names ("This is...", "The pressure..."). Only count
    # capitalized words that appear mid-sentence as entity claims.
    narration_names = set()
    for sentence in sentences:
        tokens = sentence.split()
        for token in tokens[1:]:
            m = re.match(r"^[^A-Za-z]*([A-Z][a-z]{2,})\b", token)
            if m:
                narration_names.add(m.group(1))
    if narration_names - evidence_names:
        issues.append("unsupported_entity:" + ",".join(
            sorted(narration_names - evidence_names))[:60])
    evidence_numbers = set(re.findall(r"\b\d+\b", evidence))
    narration_numbers = set(re.findall(r"\b\d+\b", text))
    if narration_numbers - evidence_numbers:
        issues.append("unsupported_number")
    return issues


def validate_lines(lines, memory) -> List[str]:
    scenes = {scene.id: scene for scene in memory.scenes}
    failures = []
    for line in lines:
        scene = scenes.get(line.beat)
        issues = check_line(line.text, scene.summary if scene else "")
        if issues:
            failures.append(f"{line.id}: {','.join(issues)}")
    return failures
