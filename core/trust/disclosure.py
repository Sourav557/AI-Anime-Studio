"""AI disclosure and provenance sidecar for exported media.

This is a signed-manifest-ready sidecar, not a C2PA certificate.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

from core.build_info import build_label
from core.ai.model_registry import generation_records


def build_disclosure(project) -> dict:
    models = {}
    for record in generation_records(project):
        key = f"{record.model_id}@{record.model_version}"
        models[key] = {
            "task": record.task,
            "license": record.license,
            "count": models.get(key, {}).get("count", 0) + 1,
        }
    plans = project.settings.get("agent_plans", [])
    ai_used = bool(models or plans)
    return {
        "schema": "anime-ai-studio/provenance-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tool": build_label(),
        "ai_generated": ai_used,
        "disclosure": (
            "This media contains AI-generated narration, translation or edits."
            if ai_used else
            "No AI-generated media is recorded for this project."
        ),
        "models": models,
        "agent_plans": len(plans) if isinstance(plans, list) else 0,
    }


def write_sidecar(project, output_path: str, project_path: str = "") -> str:
    if not os.path.exists(output_path):
        raise FileNotFoundError(output_path)
    sidecar = output_path + ".provenance.json"
    digest = hashlib.sha256()
    with open(output_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    payload = build_disclosure(project)
    payload["media"] = {
        "path": os.path.basename(output_path),
        "sha256": digest.hexdigest(),
        "bytes": os.path.getsize(output_path),
    }
    os.makedirs(os.path.dirname(os.path.abspath(sidecar)), exist_ok=True)
    with open(sidecar, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    if project_path:
        from core.trust.signing import sign_sidecar
        sign_sidecar(project_path, sidecar)
    return sidecar
