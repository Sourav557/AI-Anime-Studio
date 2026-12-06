import os

from core.ai.model_registry import (
    GenerationRecord, ModelRecord, ModelRegistry, default_registry,
    generation_records, record_generation,
)
from core.project import Project, load_project, save_project


def test_registry_resolves_by_policy():
    registry = default_registry()
    assert registry.resolve("tts", "cheapest").id == "edge-tts"
    assert registry.resolve("tts", "quality").cost_per_1k == 0.0
    assert registry.resolve("transcription", "quality").id == "whisper-large-v3"


def test_registry_round_trip(tmp_path):
    path = str(tmp_path / "models.json")
    default_registry().save(path)
    loaded = ModelRegistry.load(path)
    assert loaded.resolve("tts", "cheapest").name == "Edge TTS"


def test_generation_provenance_survives_save(tmp_path):
    project = Project(name="gen", source_type="comic", source_files=[])
    record = GenerationRecord(
        task="tts", model_id="kokoro-82m", model_version="1.0",
        prompt="The hero enters.", output="segment_1.wav",
        seed=7, cost=0.0, license="Apache-2.0", operation_id="op1")
    record_generation(project, record)
    path = str(tmp_path / "project.json")
    save_project(project, path)
    loaded = load_project(path)
    rows = generation_records(loaded)
    assert len(rows) == 1
    assert rows[0].model_id == "kokoro-82m"
    assert rows[0].seed == 7
    assert rows[0].license == "Apache-2.0"
