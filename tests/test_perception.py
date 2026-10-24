"""Tests for structured scene analysis, panel confidence, and evaluation metrics."""
import os

import pytest

from core.ingest_comic import slice_panels_from_image, slice_panels_with_boxes
from core.perception.evaluation import box_iou, panel_detection_f1, shot_boundary_f1
from core.perception.schema import SceneAnalysis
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


def test_low_confidence_is_flagged():
    from core.ai.script_validation import validate_script
    project = Project()
    project.add_segment(Segment(
        id=1, visual=Visual(start=0.0, end=5.0),
        analysis="A low-confidence beat.", narration="The hero moves.",
        word_budget=12, analysis_confidence=0.2))
    issues = validate_script(project)
    assert any(issue.code == "low_confidence" for issue in issues)
