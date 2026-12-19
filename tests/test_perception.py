"""Tests for structured scene analysis, panel confidence, and evaluation metrics."""
import os
import sys
import types

import pytest

from core.ai.script import DEFAULT_MODELS, get_provider
from core.ingest_comic import slice_panels_from_image, slice_panels_with_boxes
from core.perception.benchmark import evaluate_manifest, validate_manifest
from core.perception.calibration import ConfidenceCalibrator
from core.perception.characters import character_summary, character_timeline
from core.perception.ocr import CommandOCRBackend
from core.perception.dataset import export_project_dataset
from core.perception.evaluation import box_iou, panel_detection_f1, shot_boundary_f1
from core.perception.panels import CommandPanelDetector, get_panel_detector
from core.perception.schema import SceneAnalysis
from core.perception.shots import (
    OpenCVShotDetector, PySceneDetectShotDetector, get_shot_detector,
    scenedetect_available)
from core.project import Project, Segment, Visual


def test_scene_analysis_parses_fenced_json():
    analysis = SceneAnalysis.from_json_text(
        '```json\n{"summary":"The hero enters.","characters":["Hero"],'
        '"action":"Walks","location":"Arena","emotion":"Calm",'
        '"importance":0.7,"confidence":0.9}\n```')
    assert analysis.summary == "The hero enters."
    assert analysis.characters == ["Hero"]
    assert analysis.confidence == 0.9


def test_scene_analysis_rejects_malformed_output():
    with pytest.raises(ValueError):
        SceneAnalysis.from_json_text("not json")
    with pytest.raises(ValueError):
        SceneAnalysis.from_json_text('{"action": "no summary"}')


def test_panel_detector_returns_confidence_and_crops():
    page = os.path.abspath("samples/comic_pages/page_1.jpg")
    out_dir = os.path.abspath("qa_perception_panels")
    try:
        paths, boxes = slice_panels_with_boxes(page, out_dir)
        assert paths and len(paths) == len(boxes)
        assert all(os.path.exists(path) for path in paths)
        assert all(0.0 <= box.confidence <= 1.0 for box in boxes)
        plain = slice_panels_from_image(page, out_dir)
        assert plain == paths
    finally:
        for path in os.listdir(out_dir) if os.path.isdir(out_dir) else []:
            os.remove(os.path.join(out_dir, path))
        if os.path.isdir(out_dir):
            os.rmdir(out_dir)


def test_detection_metrics():
    assert box_iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert box_iou((0, 0, 10, 10), (20, 20, 10, 10)) == 0.0
    panel = panel_detection_f1([(0, 0, 10, 10)], [(0, 0, 10, 10)])
    assert panel["f1"] == 1.0
    shots = shot_boundary_f1([10.0, 20.0], [10.2, 20.4], tolerance=0.5)
    assert shots["f1"] == 1.0


def test_dataset_export_contains_structured_labels():
    path = os.path.abspath("qa_review_export.jsonl")
    project = Project(name="export-test")
    project.settings["script_approved"] = True
    project.add_segment(Segment(
        id=1, visual=Visual(file="samples/test.mp4", start=0.0, end=5.0),
        analysis="A hero enters.", analysis_data={"summary": "A hero enters.", "confidence": 0.8},
        analysis_confidence=0.8, narration="The hero enters.", user_edited=True,
        panel_bbox=[0, 0, 10, 10], panel_confidence=0.9))
    try:
        export_project_dataset(project, path)
        import json
        with open(path, "r", encoding="utf-8") as handle:
            row = json.loads(handle.readline())
        assert row["analysis"]["summary"] == "A hero enters."
        assert row["user_edited"] is True
        assert row["panel_bbox"] == [0, 0, 10, 10]
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_benchmark_validation_and_scoring(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"placeholder")
    manifest = {
        "name": "qa",
        "cases": [{
            "id": "clip", "kind": "video", "media": str(media),
            "shots": [0.0, 2.0],
        }],
    }
    assert validate_manifest(manifest) == []
    result = evaluate_manifest(manifest, {"clip": {"shots": [0.0, 2.1]}})
    assert result["shots"]["f1"] == 1.0


def test_backend_fallbacks_and_missing_config():
    expected = (PySceneDetectShotDetector if scenedetect_available()
                else OpenCVShotDetector)
    assert isinstance(get_shot_detector({}), expected)
    assert isinstance(get_shot_detector({"shot_backend": "opencv"}),
                      OpenCVShotDetector)
    assert get_panel_detector({}).__class__.__name__ == "HybridPanelDetector"
    with pytest.raises(ValueError):
        get_shot_detector({"shot_backend": "transnetv2"})
    with pytest.raises(ValueError):
        get_panel_detector({"panel_backend": "yolox"})


def test_command_panel_detector_parses_json(monkeypatch):
    import subprocess
    monkeypatch.setattr(
        "core.perception.panels.subprocess.run",
        lambda *a, **k: subprocess.CompletedProcess(
            a[0], 0, stdout='{"panels":[{"x":1,"y":2,"width":3,"height":4,"confidence":0.9}]}', stderr=""))
    boxes = CommandPanelDetector("detector.exe").detect("page.png")
    assert boxes[0].width == 3
    assert boxes[0].confidence == 0.9


def test_confidence_calibration_and_defaults():
    calibrator = ConfidenceCalibrator.fit([0.2, 0.4, 0.8, 0.9], [False, False, True, True])
    assert calibrator.calibrate(0.2) <= calibrator.calibrate(0.9)
    assert 0.0 <= calibrator.calibrate(0.5) <= 1.0
    assert DEFAULT_MODELS["anthropic"] == "claude-sonnet-5-5"
    assert DEFAULT_MODELS["ollama"] == "qwen2.5vl:7b"


def _fake_openai(monkeypatch):
    module = types.ModuleType("openai")

    class FakeOpenAI:
        def __init__(self, api_key=None, base_url=None, **kwargs):
            self.api_key = api_key
            self.base_url = base_url or "https://api.openai.com/v1"

    class RateLimitError(Exception):
        pass

    class APIStatusError(Exception):
        pass

    module.OpenAI = FakeOpenAI
    module.RateLimitError = RateLimitError
    module.APIStatusError = APIStatusError
    monkeypatch.setitem(sys.modules, "openai", module)


def test_omniroute_provider(monkeypatch):
    _fake_openai(monkeypatch)
    monkeypatch.setenv("OMNIROUTE_API_KEY", "test-key")
    provider = get_provider(
        "omniroute", model="claude-sonnet-5-5",
        base_url="http://localhost:20128/v1")
    assert provider.model == "claude-sonnet-5-5"
    assert "20128" in str(provider.client.base_url)


def test_omniroute_key_file(monkeypatch):
    _fake_openai(monkeypatch)
    from core.ai.openai_provider import OpenAIProvider
    key_path = os.path.abspath("qa_omni_key_file")
    with open(key_path, "w", encoding="utf-8") as handle:
        handle.write("file-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OMNIROUTE_API_KEY", raising=False)
    monkeypatch.setenv("OMNIROUTE_KEY_FILE", key_path)
    try:
        provider = OpenAIProvider(model="x", base_url="http://localhost:20128/v1")
        assert provider.api_key == "file-key"
    finally:
        os.remove(key_path)


def test_ocr_and_character_tracking(monkeypatch):
    import subprocess
    monkeypatch.setattr(
        "core.perception.ocr.subprocess.run",
        lambda *a, **k: subprocess.CompletedProcess(
            a[0], 0, stdout='{"text": "THE HERO RISES"}', stderr=""))
    assert CommandOCRBackend("ocr.exe").read("panel.png") == "THE HERO RISES"

    project = Project(name="characters")
    project.add_segment(Segment(id=1, characters=["Hero"], visual=Visual()))
    project.add_segment(Segment(id=2, characters=["Hero", "Rival"], visual=Visual()))
    assert character_timeline(project)["Hero"] == [1, 2]
    assert "Hero (2)" in character_summary(project)


def test_low_confidence_is_flagged():
    from core.ai.script_validation import validate_script
    project = Project()
    project.add_segment(Segment(
        id=1, visual=Visual(start=0.0, end=5.0),
        analysis="A low-confidence beat.", narration="The hero moves.",
        word_budget=12, analysis_confidence=0.2))
    issues = validate_script(project)
    assert any(issue.code == "low_confidence" for issue in issues)
