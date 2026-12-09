"""Cast inference and scene-level name attribution."""
from __future__ import annotations

import json
import re
from typing import List

from core.storycore.memory import StoryMemory
from core.storycore.schema import CharacterRecord


def infer_cast(memory: StoryMemory, provider=None, limit: int = 8) -> List[CharacterRecord]:
    transcript = " ".join(scene.summary for scene in memory.scenes)[:6000]
    names: List[str] = []
    if provider is not None:
        try:
            raw = provider.generate_text(
                "Identify the recurring named characters in this anime episode "
                "transcript. Return JSON {\"names\":[\"...\"]} only.\n" + transcript,
                system_prompt="You extract character names from anime dialogue.")
            start, end = raw.find("{"), raw.rfind("}")
            if start >= 0 and end > start:
                names = [str(item) for item in json.loads(
                    raw[start:end + 1]).get("names", [])]
        except Exception:
            names = []
    if not names:
        counts = {}
        for scene in memory.scenes:
            for token in re.findall(r"\b[A-Z][a-z]{2,}\b", scene.summary):
                counts[token] = counts.get(token, 0) + 1
        names = [name for name, count in sorted(
            counts.items(), key=lambda item: -item[1]) if count > 1][:limit]
    bank = []
    for index, name in enumerate(names[:limit]):
        bank.append(CharacterRecord(
            f"char_{index + 1:03d}", name,
            description="inferred from transcript"))
    # scene attribution by exact first-name mention
    for scene in memory.scenes:
        found = [character.id for character in bank
                 if character.name.lower() in scene.summary.lower()]
        if found:
            scene.characters = sorted(set(scene.characters) | set(found))
    memory.series_bible = {item.id: item.to_dict() for item in bank}
    return bank
