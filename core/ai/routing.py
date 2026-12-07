"""Model selection policy across local, cloud and accelerator targets."""
from __future__ import annotations

from dataclasses import dataclass

from core.ai.model_registry import ModelRecord, ModelRegistry


@dataclass(frozen=True)
class RouteRequest:
    task: str
    policy: str = "balanced"
    privacy: str = "any"
    max_cost: float = 0.0
    min_quality: float = 0.0
    hardware: str = ""


class ModelRouter:
    def __init__(self, registry: ModelRegistry):
        self.registry = registry

    def _eligible(self, record: ModelRecord,
                  request: RouteRequest) -> bool:
        if record.task != request.task:
            return False
        if request.privacy == "local" and record.provider == "cloud":
            return False
        if request.privacy == "cloud" and record.provider != "cloud":
            return False
        if request.max_cost > 0 and record.cost_per_1k > request.max_cost:
            return False
        if record.quality < request.min_quality:
            return False
        if request.hardware:
            hardware = record.hardware.lower()
            wanted = request.hardware.lower()
            if wanted == "npu":
                if not any(token in hardware
                           for token in ("npu", "dml", "coreml", "qnn",
                                         "openvino")):
                    return False
            elif wanted != "cpu" and wanted not in hardware:
                return False
        return True

    def route(self, request: RouteRequest) -> ModelRecord:
        candidates = [record for record in self.registry.records.values()
                      if self._eligible(record, request)]
        if not candidates:
            raise LookupError(
                f"no model for task={request.task} policy={request.policy} "
                f"privacy={request.privacy} hardware={request.hardware}")
        if request.policy == "local_first":
            local = [item for item in candidates
                     if item.provider != "cloud"]
            if local:
                candidates = local
            return max(candidates, key=lambda item: item.quality)
        if request.policy == "cheapest":
            return min(candidates, key=lambda item: item.cost_per_1k)
        if request.policy == "quality":
            return max(candidates, key=lambda item: item.quality)
        if request.policy == "local":
            local = [item for item in candidates
                     if item.provider != "cloud"]
            if not local:
                raise LookupError(f"no local model for task={request.task}")
            return max(local, key=lambda item: item.quality)
        return max(candidates, key=lambda item: item.quality
                   / max(0.01, item.cost_per_1k))

    def route_with_fallback(self, requests: list[RouteRequest]) -> ModelRecord:
        errors = []
        for request in requests:
            try:
                return self.route(request)
            except LookupError as exc:
                errors.append(str(exc))
        raise LookupError("; ".join(errors) or "no route")
