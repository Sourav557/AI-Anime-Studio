"""Model registry and generation provenance.

Every AI output should record the exact model, version, prompt, seed, cost and
licence so a project is reproducible and rights-auditable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
import uuid


@dataclass(frozen=True)
class ModelRecord:
    id: str
    name: str
    version: str
    license: str
    task: str
    provider: str = "local"
    size_mb: float = 0.0
    hardware: str = "cpu"
    quality: float = 0.5
    cost_per_1k: float = 0.0
    url: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "version": self.version,
            "license": self.license, "task": self.task,
            "provider": self.provider, "size_mb": self.size_mb,
            "hardware": self.hardware, "quality": self.quality,
            "cost_per_1k": self.cost_per_1k, "url": self.url,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ModelRecord":
        return cls(
            id=str(data["id"]), name=str(data.get("name", data["id"])),
            version=str(data.get("version", "")),
            license=str(data.get("license", "")),
            task=str(data.get("task", "")),
            provider=str(data.get("provider", "local")),
            size_mb=float(data.get("size_mb", 0.0)),
            hardware=str(data.get("hardware", "cpu")),
            quality=float(data.get("quality", 0.5)),
            cost_per_1k=float(data.get("cost_per_1k", 0.0)),
            url=str(data.get("url", "")))


class ModelRegistry:
    def __init__(self, records=None):
        self.records: dict[str, ModelRecord] = {}
        for record in records or []:
            self.register(record)

    def register(self, record: ModelRecord) -> None:
        if not record.id:
            raise ValueError("model id is required")
        self.records[record.id] = record

    def resolve(self, task: str, policy: str = "balanced",
                max_cost: float = 0.0) -> ModelRecord:
        candidates = [record for record in self.records.values()
                      if record.task == task]
        if max_cost > 0:
            candidates = [record for record in candidates
                          if record.cost_per_1k <= max_cost]
        if not candidates:
            raise LookupError(f"no registered model for task: {task}")
        if policy == "cheapest":
            return min(candidates, key=lambda item: item.cost_per_1k)
        if policy == "quality":
            return max(candidates, key=lambda item: item.quality)
        return max(candidates, key=lambda item: item.quality
                   / max(0.01, item.cost_per_1k))

    def to_dict(self) -> dict:
        return {"models": [record.to_dict()
                           for record in self.records.values()]}

    @classmethod
    def load(cls, path: str) -> "ModelRegistry":
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return cls([ModelRecord.from_dict(item)
                    for item in data.get("models", [])])

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)


def default_registry() -> ModelRegistry:
    return ModelRegistry([
        ModelRecord("edge-tts", "Edge TTS", "service", "Microsoft service",
                    "tts", "cloud", 0, "cloud", 0.80, 0.0,
                    "https://github.com/rany2/edge-tts"),
        ModelRecord("kokoro-82m", "Kokoro 82M", "1.0", "Apache-2.0",
                    "tts", "local", 330, "cpu/gpu", 0.75, 0.0),
        ModelRecord("piper", "Piper", "1.0", "MIT", "tts", "local",
                    100, "cpu", 0.55, 0.0),
        ModelRecord("faster-whisper", "faster-whisper", "1.0", "MIT",
                    "transcription", "local", 500, "cpu/gpu", 0.85, 0.0),
        ModelRecord("whisper-large-v3", "Whisper large-v3", "3.0", "MIT",
                    "transcription", "local", 3000, "gpu", 0.95, 0.0),
        ModelRecord("qwen2.5-7b", "Qwen2.5 7B", "2.5", "Apache-2.0",
                    "script", "local", 4500, "gpu", 0.80, 0.0),
    ])


@dataclass
class GenerationRecord:
    task: str
    model_id: str
    model_version: str
    prompt: str
    output: str
    seed: int = -1
    cost: float = 0.0
    license: str = ""
    operation_id: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "task": self.task, "model_id": self.model_id,
            "model_version": self.model_version, "prompt": self.prompt,
            "output": self.output, "seed": self.seed, "cost": self.cost,
            "license": self.license, "operation_id": self.operation_id,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GenerationRecord":
        return cls(
            task=str(data.get("task", "")),
            model_id=str(data.get("model_id", "")),
            model_version=str(data.get("model_version", "")),
            prompt=str(data.get("prompt", "")),
            output=str(data.get("output", "")),
            seed=int(data.get("seed", -1)),
            cost=float(data.get("cost", 0.0)),
            license=str(data.get("license", "")),
            operation_id=str(data.get("operation_id", "")),
            created_at=str(data.get("created_at", "")),
            id=str(data.get("id", uuid.uuid4().hex)))


def record_generation(project, record: GenerationRecord) -> None:
    rows = project.settings.setdefault("generations", [])
    rows.append(record.to_dict())


def generation_records(project) -> list[GenerationRecord]:
    return [GenerationRecord.from_dict(item)
            for item in project.settings.get("generations", [])
            if isinstance(item, dict)]
