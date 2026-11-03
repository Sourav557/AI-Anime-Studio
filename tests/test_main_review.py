"""Tests for entering Detection Review before ingestion."""
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from core.project import Project
from main import MainWindow


def test_review_offers_ingest_when_segments_missing(monkeypatch):
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.project = Project(source_files=["page.jpg"], source_type="comic")
    calls = []
    window.start_pipeline = lambda *args, **kwargs: calls.append((args, kwargs))
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    MainWindow.open_detection_review(window)
    assert calls and calls[0][0][0] == "ingest"
    window.deleteLater()
