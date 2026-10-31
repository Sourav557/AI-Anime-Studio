"""Parse and align a user-provided narration script to project segments."""
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from core.project import Project, Segment


@dataclass
class ScriptBlock:
    text: str
    start: Optional[float] = None
    end: Optional[float] = None


def _seconds(value: str) -> float:
    hours, minutes, rest = value.replace(",", ".").split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def parse_script(path: str) -> List[ScriptBlock]:
    with open(path, "r", encoding="utf-8-sig") as handle:
        raw = handle.read()
    raw = raw.replace("\r\n", "\n").strip()
    if not raw:
        return []
    timestamp = re.compile(
        r"(\d{1,2}:\d{2}:\d{2}[,.]\d{1,3})\s*-->\s*"
        r"(\d{1,2}:\d{2}:\d{2}[,.]\d{1,3})")
    if timestamp.search(raw):
        blocks = []
        for chunk in re.split(r"\n\s*\n", raw):
            lines = [line.strip() for line in chunk.splitlines() if line.strip()]
            match = next((timestamp.search(line) for line in lines if timestamp.search(line)), None)
            if not match:
                continue
            text = " ".join(
                line for line in lines
                if not timestamp.search(line) and not line.isdigit())
            if text:
                blocks.append(ScriptBlock(text, _seconds(match.group(1)), _seconds(match.group(2))))
        return blocks
    blocks = [part.strip() for part in re.split(r"\n\s*\n", raw) if part.strip()]
    if len(blocks) <= 1:
        blocks = [line.strip() for line in raw.splitlines() if line.strip()]
    return [ScriptBlock(" ".join(part.split())) for part in blocks]


def auto_assign(blocks: Sequence[ScriptBlock], segments: Sequence[Segment]) -> List[Optional[int]]:
    """Return a segment index for every block, using time overlap when possible."""
    if not segments:
        return [None] * len(blocks)
    assignments: List[Optional[int]] = [None] * len(blocks)
    timed = all(block.start is not None and block.end is not None for block in blocks)
    if timed and any(segment.visual.type == "clip" for segment in segments):
        for index, block in enumerate(blocks):
            best = None
            best_overlap = -1.0
            for segment_index, segment in enumerate(segments):
                if segment.visual.type != "clip":
                    continue
                overlap = min(block.end, segment.visual.end) - max(block.start, segment.visual.start)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best = segment_index
            assignments[index] = best if best_overlap > 0 else min(index, len(segments) - 1)
    else:
        for index in range(len(blocks)):
            assignments[index] = min(index, len(segments) - 1)
    return assignments


def assemble_narration(
    blocks: Sequence[ScriptBlock],
    assignments: Sequence[Optional[int]],
    segments: Sequence[Segment],
) -> List[str]:
    result = ["" for _ in segments]
    for block, assigned in zip(blocks, assignments):
        if assigned is not None and 0 <= assigned < len(result):
            result[assigned] = (result[assigned] + " " + block.text).strip()
    return result


def apply_script(
    project: Project,
    blocks: Sequence[ScriptBlock],
    assignments: Sequence[Optional[int]],
) -> int:
    narrations = assemble_narration(blocks, assignments, project.segments)
    applied = 0
    for segment, narration in zip(project.segments, narrations):
        if not narration:
            continue
        segment.narration = narration
        segment.user_edited = True
        segment.audio = type(segment.audio)()
        applied += 1
    if applied:
        project.settings["script_approved"] = False
    return applied
