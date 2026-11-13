"""Tests for persistent batch export queue."""
from core.editor.export_queue import clear_queue, load_queue, save_queue


def test_queue_roundtrip(tmp_path):
    project = tmp_path / "project.json"
    jobs = [
        ("video_1080.mp4", {"width": 1080, "height": 1920, "fps": 30}),
        ("video_720.mp4", {"width": 720, "height": 1280, "fps": 30}),
    ]
    save_queue(str(project), jobs)
    restored = load_queue(str(project))
    assert len(restored) == 2
    assert restored[0][0].endswith("video_1080.mp4")
    assert restored[0][1]["width"] == 1080
    clear_queue(str(project))
    assert load_queue(str(project)) == []
