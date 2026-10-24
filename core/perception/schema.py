"""Structured, confidence-scored scene observations."""
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class SceneAnalysis:
    summary: str
    characters: List[str] = field(default_factory=list)
    action: str = ""
    location: str = ""
    emotion: str = ""
    importance: float = 0.5
    confidence: float = 0.0

    @classmethod
    def from_json_text(cls, text: str) -> "SceneAnalysis":
        raw = (text or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.lower().startswith("json"):
                raw = raw[4:].strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end < start:
            raise ValueError("Provider did not return a JSON object for scene analysis.")
        try:
            data = json.loads(raw[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid scene-analysis JSON: {exc}") from exc
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SceneAnalysis":
        summary = str(data.get("summary") or "").strip()
        if not summary:
            raise ValueError("Scene analysis is missing a summary.")
        characters = data.get("characters") or []
        if not isinstance(characters, list):
            characters = [str(characters)]
        importance = float(data.get("importance", 0.5))
        confidence = float(data.get("confidence", 0.0))
        return cls(
            summary=summary,
            characters=[str(value).strip() for value in characters if str(value).strip()],
            action=str(data.get("action") or "").strip(),
            location=str(data.get("location") or "").strip(),
            emotion=str(data.get("emotion") or "").strip(),
            importance=max(0.0, min(1.0, importance)),
            confidence=max(0.0, min(1.0, confidence)),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "characters": list(self.characters),
            "action": self.action,
            "location": self.location,
            "emotion": self.emotion,
            "importance": self.importance,
            "confidence": self.confidence,
        }
