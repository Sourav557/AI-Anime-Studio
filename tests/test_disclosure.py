import json
import os

from core.ai.model_registry import GenerationRecord, record_generation
from core.project import Project
from core.trust.disclosure import build_disclosure, write_sidecar


def test_disclosure_lists_models_and_plans():
    project = Project(name="prov", source_type="comic", source_files=[])
    project.settings["agent_plans"] = [{"intent": "test"}]
    record_generation(project, GenerationRecord(
        task="tts", model_id="edge-tts", model_version="service",
        prompt="hello", output="a.wav", license="Microsoft service"))
    data = build_disclosure(project)
    assert data["ai_generated"] is True
    assert "edge-tts@service" in data["models"]
    assert data["agent_plans"] == 1


def test_sidecar_hash_and_disclosure(tmp_path):
    media = tmp_path / "out.mp4"
    media.write_bytes(b"not really an mp4")
    project = Project(name="prov", source_type="comic", source_files=[])
    sidecar = write_sidecar(project, str(media))
    payload = json.loads(open(sidecar, encoding="utf-8").read())
    assert payload["media"]["bytes"] == 17
    assert len(payload["media"]["sha256"]) == 64
    assert "disclosure" in payload

