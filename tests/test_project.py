"""Tests for core/project.py storage, validation, and helpers."""
import json
import os
import pytest
from core.project import Project, Segment, Visual, Dialogue, Audio, save_project, load_project

def test_project_roundtrip(tmp_path):
    p_path = str(tmp_path / "project.json")
    proj = Project(name="test_ep1", source_type="anime", source_files=["samples/test.mp4"])
    seg = Segment(id=1, analysis="hero appears", word_budget=20)
    seg.dialogue.append(Dialogue(start=0.0, end=2.0, text="Hello world"))
    proj.add_segment(seg)

    save_project(proj, p_path)
    assert os.path.exists(p_path)

    loaded = load_project(p_path)
    assert loaded.name == "test_ep1"
    assert loaded.source_type == "anime"
    assert loaded.source_files == ["samples/test.mp4"]
    assert len(loaded.segments) == 1
    assert loaded.segments[0].id == 1
    assert loaded.segments[0].analysis == "hero appears"
    assert loaded.segments[0].dialogue[0].text == "Hello world"

def test_invalid_schema_version(tmp_path):
    p_path = str(tmp_path / "bad_schema.json")
    with open(p_path, "w") as f:
        json.dump({"schema_version": 99, "name": "bad"}, f)

    with pytest.raises(ValueError, match="Unsupported schema version"):
        load_project(p_path)

def test_corrupted_json(tmp_path):
    p_path = str(tmp_path / "corrupt.json")
    with open(p_path, "w") as f:
        f.write("{ invalid json ...")

    with pytest.raises(ValueError, match="Corrupted project JSON"):
        load_project(p_path)

def test_project_helpers():
    proj = Project(name="helpers")
    seg = Segment(id=1, narration="initial")
    proj.add_segment(seg)

    assert proj.get_segment(1) is not None
    assert proj.get_segment(2) is None

    proj.update_segment(1, narration="updated", word_budget=25)
    assert proj.get_segment(1).narration == "updated"
    assert proj.get_segment(1).word_budget == 25

    proj.mark_user_edited(1, True)
    assert proj.get_segment(1).user_edited is True
