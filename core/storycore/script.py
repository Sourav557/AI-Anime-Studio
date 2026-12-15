"""LLM-assisted anime recap script director."""
from __future__ import annotations

import json
import re
from typing import List, Optional

from core.storycore.memory import StoryMemory
from core.storycore.schema import NarrationLine

SYSTEM = (
    "You are a senior anime recap director. Write a faithful, hook-first "
    "narration script grounded only in the provided scene evidence. Return "
    "JSON with a lines array. Every line must have id, text, target_seconds, "
    "characters and intent. Do not invent events that are not in the evidence.")


def _parse(text: str) -> List[dict]:
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start:end + 1]
    data = json.loads(text)
    rows = data.get("lines", data if isinstance(data, list) else [])
    return rows if isinstance(rows, list) else []


def write_script(memory: StoryMemory, target_seconds: float,
                 provider=None, max_lines: int = 24) -> List[NarrationLine]:
    scenes = memory.scenes[:max_lines]
    evidence = [{
        "scene_id": scene.id,
        "time": [round(scene.start, 2), round(scene.end, 2)],
        "summary": scene.summary,
        "characters": scene.characters,
        "importance": scene.importance,
        "visual": scene.visual,
        "shots": [{"shot_id": shot.id, "visual": shot.visual}
                  for shot in memory.shots
                  if scene.start <= shot.start <= scene.end and shot.visual],
    } for scene in scenes]
    prompt = (
        f"Target recap length: {target_seconds:.1f} seconds. "
        f"Scene evidence:\n{json.dumps(evidence, ensure_ascii=False)}\n"
        "Return a hook-first script with one line per scene. Keep each line "
        "short enough for its share of the target duration. Use only the "
        "evidence. Every line must include a shot_id from the provided shots. "
        "JSON only.")
    if provider is not None:
        try:
            raw = provider.generate_text(prompt, system_prompt=SYSTEM)
            rows = _parse(raw)
            lines = []
            for index, row in enumerate(rows):
                text = str(row.get("text", "")).strip()
                if not text:
                    continue
                default_duration = target_seconds / max(1, len(rows))
                duration = float(row.get("target_seconds", default_duration))
                duration = max(0.8, min(duration, target_seconds))
                line = NarrationLine(
                    id=str(row.get("id", f"line_{index + 1:03d}")),
                    text=text[:300],
                    target_seconds=duration,
                    characters=[str(item) for item in row.get("characters", [])],
                    intent=str(row.get("intent", "action")),
                    beat=str(row.get("beat", "")),
                    shot_id=str(row.get("shot_id", "")),
                )
                lines.append(line)
            if lines:
                return _ensure_unique_shots(lines, memory)
        except Exception:
            pass
    return _fallback(memory, target_seconds, max_lines)


def _fallback(memory: StoryMemory, target_seconds: float,
              max_lines: int) -> List[NarrationLine]:
    scenes = [scene for scene in memory.scenes if scene.shot_ids]
    count = max(1, min(max_lines, len(scenes)))
    per_line = max(1.0, target_seconds / count)
    rows = []
    for index, scene in enumerate(scenes[:count]):
        text = scene.summary.strip() or f"Scene {index + 1}: the story continues."
        rows.append(NarrationLine(
            f"line_{index + 1:03d}", text[:240], per_line,
            characters=list(scene.characters), beat=scene.beat))
    return rows


def _ensure_unique_shots(lines, memory):
    described = [shot.id for shot in memory.shots
                 if shot.visual and shot.brightness >= 0.18
                 and shot.sharpness >= 0.04]
    used = set()
    for line in lines:
        if line.shot_id not in described or line.shot_id in used:
            line.shot_id = next(
                (sid for sid in described if sid not in used), "")
        if line.shot_id:
            used.add(line.shot_id)
    return lines


def fit_word_budget(lines, target_seconds: float,
                    words_per_second: float = 2.5):
    """Sentence-aware trim so narration never ends mid-clause."""
    import re
    budget = max(8, int(target_seconds * words_per_second))
    total = sum(len(line.text.split()) for line in lines)
    if total <= budget:
        return lines
    originals = [line.text for line in lines]
    ratio = budget / max(1, total)
    for line in lines:
        allowed = max(4, int(round(len(line.text.split()) * ratio)))
        sentences = [part.strip() for part in re.split(
            r"(?<=[.!?])\s+", line.text) if part.strip()]
        chosen, count = [], 0
        for sentence in sentences:
            size = len(sentence.split())
            if count + size <= allowed:
                chosen.append(sentence)
                count += size
            elif count < allowed * 0.8:
                chosen.append(sentence)
                count += size
                break
            elif not chosen:
                words = sentence.split()[:allowed]
                while words and words[-1].lower().strip(",;:") in {
                        "and", "but", "while", "as", "that", "which",
                        "when", "if", "to", "of", "the", "a", "an", "he",
                        "she", "they", "his", "her"}:
                    words.pop()
                chosen.append(" ".join(words).rstrip(" ,;:") + ".")
                break
            else:
                break
        line.text = " ".join(chosen) or line.text[:200]
        if line.text and line.text[-1] not in ".!?":
            line.text += "."
        line.target_seconds = max(0.8, target_seconds / max(1, len(lines)))
    kept = sum(len(line.text.split()) for line in lines)
    if kept < budget * 0.8 and total <= budget * 1.15:
        for line, original in zip(lines, originals):
            line.text = original
            line.target_seconds = max(0.8, target_seconds / max(1, len(lines)))
    return lines
