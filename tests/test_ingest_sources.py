"""Tests for multi-source ingestion and PDF chapters."""
import os
import shutil

from PIL import Image

from core.ingest_sources import ingest_project_sources
from core.pdf_ingest import pdf_to_images
from core.perception.panels import PanelBox
from core.project import Project, Segment, Visual
from core.transcribe import transcribe_project_segments


def test_multiple_videos_are_all_ingested(monkeypatch):
    first = os.path.abspath("qa_multi_a.mp4")
    second = os.path.abspath("qa_multi_b.mp4")
    shutil.copyfile("samples/test.mp4", first)
    shutil.copyfile("samples/test.mp4", second)
    try:
        def fake_ingest(path, on_progress=None, settings=None):
            return [{
                "id": 1,
                "visual": {"type": "clip", "file": path, "start": 0.0, "end": 1.0, "crop": None},
                "dialogue": [], "analysis": "", "narration": "", "word_budget": 5,
                "audio": {"file": None, "duration": None},
                "characters": [], "hook_score": None, "user_edited": False,
            }]
        monkeypatch.setattr("core.ingest_sources.ingest_video", fake_ingest)
        project = Project(name="multi-video")
        project.source_files = [first, second]
        count = ingest_project_sources(project)
        assert count == 2
        assert [seg.visual.file for seg in project.segments] == [first, second]
        assert project.source_type == "anime"
    finally:
        for path in (first, second):
            if os.path.exists(path):
                os.remove(path)


def test_transcription_groups_multiple_videos(monkeypatch):
    first = os.path.abspath("qa_transcribe_a.mp4")
    second = os.path.abspath("qa_transcribe_b.mp4")
    shutil.copyfile("samples/test.mp4", first)
    shutil.copyfile("samples/test.mp4", second)
    try:
        monkeypatch.setattr("core.transcribe.get_cached_result", lambda *a, **k: None)
        monkeypatch.setattr("core.transcribe.set_cached_result", lambda *a, **k: None)
        monkeypatch.setattr(
            "core.transcribe.transcribe_video",
            lambda path, **_kw: [{"start": 0.0, "end": 1.0, "text": f"from {os.path.basename(path)}"}])
        project = Project(name="transcribe-multi")
        project.source_files = [first, second]
        project.segments = [
            Segment(id=1, visual=Visual(file=first, start=0.0, end=1.0)),
            Segment(id=2, visual=Visual(file=second, start=0.0, end=1.0)),
        ]
        transcribe_project_segments(project)
        assert project.segments[0].dialogue[0].text == "from qa_transcribe_a.mp4"
        assert project.segments[1].dialogue[0].text == "from qa_transcribe_b.mp4"
    finally:
        for path in (first, second):
            if os.path.exists(path):
                os.remove(path)


def test_image_source_labels_use_filename(monkeypatch, tmp_path):
    first = tmp_path / "page_a.jpg"
    second = tmp_path / "page_b.jpg"
    Image.new("RGB", (200, 300), "white").save(first)
    Image.new("RGB", (200, 300), "white").save(second)

    def fake_slice(image_path, output_dir, min_height=100, settings=None):
        return [image_path], [PanelBox(0, 0, 200, 300, 0.9)]

    monkeypatch.setattr("core.ingest_sources.slice_panels_with_boxes", fake_slice)
    project = Project(name="image-labels")
    project.source_files = [str(first), str(second)]
    ingest_project_sources(project)
    assert {segment.source_label for segment in project.segments} == {
        "page_a.jpg", "page_b.jpg"}


def test_pdf_chapters_render_and_slice():
    pdf_paths = []
    source_image = os.path.abspath("samples/comic_pages/page_1.jpg")
    image = Image.open(source_image).convert("RGB")
    for name in ("qa_chapter_a.pdf", "qa_chapter_b.pdf"):
        pdf_path = os.path.abspath(name)
        image.save(pdf_path, "PDF", resolution=150.0)
        pdf_paths.append(pdf_path)
    try:
        pages = pdf_to_images(pdf_paths[0])
        assert len(pages) == 1
        assert os.path.exists(pages[0])

        project = Project(name="pdf-chapters")
        project.source_files = pdf_paths
        count = ingest_project_sources(project)
        assert count >= 2
        assert project.source_type == "comic"
        assert all(seg.visual.type == "image" for seg in project.segments)
        assert all(os.path.exists(seg.visual.file) for seg in project.segments)
        labels = {seg.source_label for seg in project.segments}
        assert any("qa_chapter_a.pdf" in label for label in labels)
        assert any("qa_chapter_b.pdf" in label for label in labels)
    finally:
        for path in pdf_paths:
            if os.path.exists(path):
                os.remove(path)
