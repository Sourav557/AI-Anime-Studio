"""Regression test: analyzing an imported video must auto-ingest it first."""
import os
import sys

import pytest
from PySide6.QtWidgets import QApplication

from core.project import Project, save_project
from main import WorkerThread


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_write_narration_auto_prepares_long_video(qapp, monkeypatch):
    monkeypatch.setattr(
        "core.ai.analysis._frames_for_segment",
        lambda segment, frame_count=3: ["samples/comic_pages/page_1.jpg"])
    path = os.path.abspath("qa_worker_script.json")
    project = Project(name="worker-script")
    project.source_files = [os.path.abspath("samples/test.mp4")]
    project.settings["llm"] = "mock"
    save_project(project, path)
    errors = []
    worker = WorkerThread(project, "script", project_path=path)
    worker.error.connect(errors.append)
    try:
        worker.run()
        assert not errors, errors[0] if errors else ""
        assert project.segments
        assert project.settings.get("story_outline")
        assert project.segments[0].narration
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_analyze_long_video_auto_ingests(qapp, monkeypatch):
    monkeypatch.setattr(
        "core.ai.analysis._frames_for_segment",
        lambda segment, frame_count=3: ["samples/comic_pages/page_1.jpg"])
    path = os.path.abspath("qa_worker_analyze.json")
    project = Project(name="worker-analyze")
    project.source_files = [os.path.abspath("samples/test.mp4")]
    project.settings["llm"] = "mock"
    save_project(project, path)
    messages = []
    errors = []
    worker = WorkerThread(project, "analyze", project_path=path)
    worker.finished.connect(messages.append)
    worker.error.connect(errors.append)
    try:
        worker.run()
        assert not errors, errors[0] if errors else ""
        assert project.segments
        assert any(seg.analysis for seg in project.segments)
        assert messages and "Analyzed" in messages[0]
        assert os.path.exists(path)
    finally:
        if os.path.exists(path):
            os.remove(path)
