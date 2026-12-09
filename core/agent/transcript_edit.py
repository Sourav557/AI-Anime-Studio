"""Word-level transcript editing primitives.

The editor works on timed words, not on prose. It produces cut spans that can
be applied to an audio clip or used to drive a transcript-first timeline.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

FILLERS = {
    "um", "uh", "erm", "hmm", "mmm", "uhh", "umm", "ah", "eh",
}


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str

    @property
    def token(self) -> str:
        return self.text.strip().lower().strip(".,!?;:\"'")


def words_from_dialogues(rows: Iterable[dict]) -> List[Word]:
    words = []
    for row in rows:
        try:
            start = float(row.get("start", 0.0))
            end = float(row.get("end", start))
            text = str(row.get("text", "")).strip()
        except (TypeError, ValueError):
            continue
        if text and end > start >= 0:
            words.append(Word(start, end, text))
    return sorted(words, key=lambda word: (word.start, word.end))


def filler_spans(words: Sequence[Word]) -> List[Tuple[float, float]]:
    return [(word.start, word.end) for word in words
            if word.token in FILLERS]


def pause_spans(words: Sequence[Word],
                min_pause: float = 0.45) -> List[Tuple[float, float]]:
    rows = []
    for previous, current in zip(words, words[1:]):
        gap = current.start - previous.end
        if gap >= min_pause:
            # Preserve a short natural breath on each side.
            keep = min(0.12, gap / 4.0)
            rows.append((previous.end + keep, current.start - keep))
    return [(start, end) for start, end in rows if end - start > 0.05]


def repeated_spans(words: Sequence[Word], window: int = 4
                   ) -> List[Tuple[float, float]]:
    """Remove an immediate repeated word window, e.g. false starts."""
    rows = []
    index = 0
    while index + window * 2 <= len(words):
        first = [word.token for word in words[index:index + window]]
        second = [word.token for word in
                  words[index + window:index + window * 2]]
        if first == second and any(first):
            rows.append((words[index].start, words[index + window - 1].end))
            index += window * 2
            continue
        index += 1
    return rows


def merge_spans(spans: Iterable[Tuple[float, float]],
                join: float = 0.06) -> List[Tuple[float, float]]:
    ordered = sorted((max(0.0, float(a)), max(0.0, float(b)))
                     for a, b in spans if b > a)
    merged: List[List[float]] = []
    for start, end in ordered:
        if merged and start <= merged[-1][1] + join:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def cut_plan(words: Sequence[Word], remove_fillers: bool = True,
             remove_pauses: bool = True, min_pause: float = 0.45,
             remove_repeats: bool = True) -> List[Tuple[float, float]]:
    spans: List[Tuple[float, float]] = []
    if remove_fillers:
        spans.extend(filler_spans(words))
    if remove_pauses:
        spans.extend(pause_spans(words, min_pause))
    if remove_repeats:
        spans.extend(repeated_spans(words))
    return merge_spans(spans)


def kept_duration(words: Sequence[Word],
                  cuts: Sequence[Tuple[float, float]]) -> float:
    if not words:
        return 0.0
    start, end = words[0].start, words[-1].end
    removed = sum(max(0.0, min(b, end) - max(a, start)) for a, b in cuts)
    return max(0.0, end - start - removed)


def text_after_cuts(words: Sequence[Word],
                    cuts: Sequence[Tuple[float, float]]) -> str:
    def removed(word: Word) -> bool:
        midpoint = (word.start + word.end) / 2.0
        return any(start <= midpoint <= end for start, end in cuts)

    return " ".join(word.text for word in words if not removed(word))
