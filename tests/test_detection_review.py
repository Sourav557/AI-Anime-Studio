"""Tests for the visual Detection Review window."""
import os
import sys

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.project import Project, Segment, Visual, load_project, save_project
from ui.components.detection_review import (
    BoxEditDialog, DetectionReviewDialog, EditablePanelBox,
)


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_review_shows_numbered_panels(qapp):
    source = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(name="review")
    project.source_files = [source]
    project.segments = [
        Segment(
            id=1, visual=Visual(type="image", file=source),
            source_path=source, source_label="page_1.jpg",
            panel_bbox=[0, 0, 300, 200], panel_confidence=0.9,
            analysis="First panel", narration="First narration."),
        Segment(
            id=2, visual=Visual(type="image", file=source),
            source_path=source, source_label="page_1.jpg",
            panel_bbox=[300, 200, 300, 200], panel_confidence=0.8,
            analysis="Second panel", narration="Second narration."),
    ]
    dialog = DetectionReviewDialog(project)
    assert len(dialog.entries) == 2
    assert dialog.list.count() == 3
    assert "Panel 1/2" in dialog.meta.text()
    dialog._select_index(1)
    qapp.processEvents()
    assert "Panel 2/2" in dialog.meta.text()
    assert dialog.analysis.toPlainText() == "Second panel"
    assert len(dialog.view.scene().items()) >= 3
    assert dialog.scroll.maximum() == 1
    dialog.scroll.setValue(1)
    qapp.processEvents()
    assert dialog.current_index == 1
    dialog._move_current(-1)
    assert project.segments[0].id == 2
    assert dialog.changed is True
    dialog.close()


def test_panel_box_can_be_dragged(qapp):
    source = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(name="drag")
    project.source_files = [source]
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file=source), source_path=source,
        source_label="page_1.jpg", panel_bbox=[20, 20, 300, 200])]
    dialog = DetectionReviewDialog(project)
    dialog.resize(1000, 700)
    dialog.show()
    qapp.processEvents()
    box = next(
        item for item in dialog.view.scene().items()
        if isinstance(item, EditablePanelBox))
    center = dialog.view.mapFromScene(box.sceneBoundingRect().center())
    QTest.mousePress(dialog.view.viewport(), Qt.LeftButton, Qt.NoModifier, center)
    QTest.mouseMove(dialog.view.viewport(), center + QPoint(30, 20), 20)
    QTest.mouseRelease(
        dialog.view.viewport(), Qt.LeftButton, Qt.NoModifier, center + QPoint(30, 20))
    qapp.processEvents()
    assert project.segments[0].panel_bbox != [20, 20, 300, 200]
    assert dialog.changed
    dialog.close()


def test_merge_and_split_panels(qapp, tmp_path):
    import shutil
    source = str(tmp_path / "page.jpg")
    shutil.copyfile(os.path.abspath("samples/comic_pages/page_1.jpg"), source)
    project = Project(name="merge-split")
    project.source_files = [source]
    project.segments = [
        Segment(id=1, visual=Visual(type="image", file=source), source_path=source,
                source_label="page.jpg", panel_bbox=[0, 0, 200, 200]),
        Segment(id=2, visual=Visual(type="image", file=source), source_path=source,
                source_label="page.jpg", panel_bbox=[0, 200, 200, 200]),
    ]
    dialog = DetectionReviewDialog(project)
    dialog._select_index(0)
    dialog._merge_next()
    assert len(project.segments) == 1
    assert project.segments[0].panel_bbox[3] == 400
    dialog._split_current()
    assert len(project.segments) == 2
    assert sum(seg.panel_bbox[3] for seg in project.segments) == 400
    dialog.close()


def test_draw_delete_and_export_masks(qapp, tmp_path, monkeypatch):
    import shutil
    source = str(tmp_path / "page.jpg")
    shutil.copyfile(os.path.abspath("samples/comic_pages/page_1.jpg"), source)
    project = Project(name="annotate")
    project.source_files = [source]
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file=source), source_path=source,
        source_label="page.jpg", panel_bbox=[0, 0, 200, 200])]
    dialog = DetectionReviewDialog(project)
    dialog.btn_draw.setChecked(True)
    dialog.view.set_draw_mode(True)
    dialog._draw_panel(QRectF(10, 10, 100, 100))
    dialog._draw_panel(QRectF(120, 120, 80, 80))
    assert len(project.segments) == 3
    assert project.segments[1].panel_bbox[2] == 100
    assert dialog.btn_draw.isChecked()
    dialog._delete_current()
    dialog._delete_current()
    assert len(project.segments) == 1
    dialog._draw_panel(QRectF(10, 10, 100, 100))
    before = list(project.segments[-1].panel_bbox)
    dialog._resize_panel(20)
    assert project.segments[-1].panel_bbox[2] == before[2] + 20
    dialog._resize_panel(-20)
    assert project.segments[-1].panel_bbox[2] == before[2]
    output = tmp_path / "exported"
    monkeypatch.setattr(
        "ui.components.detection_review.QFileDialog.getExistingDirectory",
        lambda *args, **kwargs: str(output))
    dialog._export_masks()
    assert (output / "images").exists()
    assert (output / "masks").exists()
    assert (output / "dataset.json").exists()
    assert (output / "train.txt").exists()
    assert (output / "panels").exists()
    assert (output / "annotations.json").exists()
    assert len(list((output / "panels").glob("*.jpg"))) == 2
    dialog.close()


def test_wheel_does_not_change_panel(qapp):
    from ui.components.detection_review import ZoomView
    from PySide6.QtWidgets import QGraphicsScene
    view = ZoomView()
    scene = QGraphicsScene()
    scene.setSceneRect(0, 0, 100, 1000)
    view.setScene(scene)
    steps = []
    view.stepRequested.connect(steps.append)

    class Wheel:
        def modifiers(self):
            return Qt.NoModifier

        def angleDelta(self):
            return QPoint(0, -120)

        def accept(self):
            pass

    view.scale(3, 3)
    before = view.verticalScrollBar().value()
    view.wheelEvent(Wheel())
    assert steps == []
    assert view.verticalScrollBar().value() > before


def test_mouse_drag_creates_a_panel(qapp):
    src = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(source_files=[src], segments=[
        Segment(id=1, visual=Visual(type="image", file=src),
                source_path=src, source_label="page_1.jpg",
                panel_bbox=[0, 0, 200, 200])])
    dialog = DetectionReviewDialog(project)
    dialog.show()
    qapp.processEvents()
    dialog.view.set_draw_mode(True)
    start = dialog.view.mapFromScene(QPointF(300, 300))
    end = dialog.view.mapFromScene(QPointF(420, 420))
    QTest.mousePress(dialog.view.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(dialog.view.viewport(), end)
    QTest.mouseRelease(dialog.view.viewport(), Qt.LeftButton, pos=end)
    assert len(project.segments) == 2
    dialog.close()


def test_mouse_handle_resizes_without_creating_panel(qapp):
    src = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(source_files=[src], segments=[
        Segment(id=1, visual=Visual(type="image", file=src),
                source_path=src, source_label="page_1.jpg",
                panel_bbox=[20, 20, 200, 200])])
    dialog = DetectionReviewDialog(project)
    dialog.show()
    qapp.processEvents()
    dialog.view.set_draw_mode(True)
    box = next(
        item for item in dialog.view.scene().items()
        if isinstance(item, EditablePanelBox))
    before = list(project.segments[0].panel_bbox)
    start = dialog.view.mapFromScene(box.sceneBoundingRect().topLeft())
    end = dialog.view.mapFromScene(
        box.sceneBoundingRect().topLeft() + QPointF(30, 30))
    QTest.mousePress(dialog.view.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(dialog.view.viewport(), end)
    QTest.mouseRelease(dialog.view.viewport(), Qt.LeftButton, pos=end)
    assert len(project.segments) == 1
    assert project.segments[0].panel_bbox != before
    dialog.close()


def test_trim_white_margins_updates_panel(qapp, tmp_path):
    image = np.full((300, 500, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (50, 40), (450, 260), (20, 80, 160), -1)
    source = str(tmp_path / "white_margin_panel.jpg")
    cv2.imwrite(source, image)
    project = Project(source_files=[source], segments=[
        Segment(id=1, visual=Visual(type="image", file=source),
                source_path=source, source_label="panel.jpg",
                panel_bbox=[0, 0, 500, 300])])
    dialog = DetectionReviewDialog(project)
    dialog._trim_margins()
    assert project.segments[0].panel_bbox == [50, 40, 401, 221]
    assert project.segments[0].visual.file != source
    assert os.path.exists(project.segments[0].visual.file)
    dialog.close()


def test_trim_bubbles_shrinks_panel_and_saves_crop(qapp, tmp_path):
    image = np.full((300, 500, 3), 80, dtype=np.uint8)
    cv2.ellipse(image, (250, 55), (180, 100), 0, 0, 360, (255, 255, 255), -1)
    cv2.ellipse(image, (250, 55), (180, 100), 0, 0, 360, (0, 0, 0), 3)
    cv2.putText(image, "HELLO", (150, 60), cv2.FONT_HERSHEY_SIMPLEX,
                1.5, (0, 0, 0), 4)
    source = str(tmp_path / "bubble_panel.jpg")
    cv2.imwrite(source, image)
    project = Project(source_files=[source], segments=[
        Segment(id=1, visual=Visual(type="image", file=source),
                source_path=source, source_label="bubble_panel.jpg",
                panel_bbox=[0, 0, 500, 300])])
    dialog = DetectionReviewDialog(project)
    dialog._trim_bubbles()
    assert project.segments[0].panel_bbox != [0, 0, 500, 300]
    assert project.segments[0].visual.file != source
    assert os.path.exists(project.segments[0].visual.file)
    dialog.close()


def test_can_draw_first_panel_when_detection_is_empty(qapp):
    src = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(source_files=[src])
    dialog = DetectionReviewDialog(project)
    dialog.show()
    dialog._draw_panel(QRectF(10, 10, 100, 100))
    assert len(project.segments) == 1
    assert dialog.title.text().startswith("Segment")
    dialog._delete_current()
    assert project.segments == []
    assert "No panels" in dialog.title.text()
    dialog.close()


def test_drawing_preserves_zoom_and_scroll(qapp, tmp_path):
    import shutil
    source = str(tmp_path / "page.jpg")
    shutil.copyfile(os.path.abspath("samples/comic_pages/page_1.jpg"), source)
    project = Project(source_files=[source], segments=[
        Segment(id=1, visual=Visual(type="image", file=source),
                source_path=source, source_label="page.jpg",
                panel_bbox=[0, 0, 200, 200])])
    dialog = DetectionReviewDialog(project)
    dialog.show()
    dialog.view.scale(3, 3)
    before = dialog.view.transform().m11()
    center = dialog.view.mapToScene(dialog.view.viewport().rect().center())
    dialog._draw_panel(QRectF(10, 10, 80, 80))
    assert dialog.view.transform().m11() == pytest.approx(before)
    after = dialog.view.mapToScene(dialog.view.viewport().rect().center())
    assert after.x() == pytest.approx(center.x(), abs=2)
    assert after.y() == pytest.approx(center.y(), abs=2)
    dialog.close()


def test_multiple_drawn_panels_persist_after_save(qapp, tmp_path):
    import shutil
    source = str(tmp_path / "page.jpg")
    shutil.copyfile(os.path.abspath("samples/comic_pages/page_1.jpg"), source)
    project = Project(name="persist")
    project.source_files = [source]
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file=source), source_path=source,
        source_label="page.jpg", panel_bbox=[0, 0, 200, 200])]
    dialog = DetectionReviewDialog(project)
    dialog._draw_panel(QRectF(10, 10, 100, 100))
    dialog._resize_panel(20)
    dialog._draw_panel(QRectF(130, 130, 80, 80))
    assert len(project.segments) == 3
    boxes = [
        item for item in dialog.view.scene().items()
        if isinstance(item, EditablePanelBox)
    ]
    assert len(boxes) == 3
    path = tmp_path / "project.json"
    save_project(project, str(path))
    loaded = load_project(path)
    assert len(loaded.segments) == 3
    assert loaded.segments[1].panel_bbox[2] == 120
    dialog.close()


def test_scroll_buttons_do_not_change_panel(qapp):
    src = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(source_files=[src], segments=[
        Segment(id=1, visual=Visual(type="image", file=src),
                source_path=src, source_label="page_1.jpg",
                panel_bbox=[0, 0, 200, 200])])
    dialog = DetectionReviewDialog(project)
    steps = []
    dialog.view.stepRequested.connect(steps.append)
    dialog.view.scale(3, 3)
    dialog._scroll_view(120)
    h_before = dialog.view.horizontalScrollBar().value()
    dialog._scroll_view(120, horizontal=True)
    assert dialog.view.horizontalScrollBar().value() >= h_before
    assert steps == []
    dialog.close()


def test_draw_mode_can_still_target_existing_panel(qapp):
    src = os.path.abspath("samples/comic_pages/page_1.jpg")
    project = Project(source_files=[src], segments=[
        Segment(id=1, visual=Visual(type="image", file=src),
                source_path=src, source_label="page_1.jpg",
                panel_bbox=[10, 10, 200, 200])])
    dialog = DetectionReviewDialog(project)
    dialog.show()
    dialog.btn_draw.setChecked(True)
    dialog.view.set_draw_mode(True)
    box = next(
        item for item in dialog.view.scene().items()
        if isinstance(item, EditablePanelBox))
    point = dialog.view.mapFromScene(box.sceneBoundingRect().center())
    assert dialog.view._panel_at(point) is box
    dialog.close()


def test_panel_has_eight_resize_handles(qapp):
    segment = Segment(id=1, visual=Visual(type="image", file="x.jpg"))
    box = EditablePanelBox(
        QRectF(0, 0, 200, 100), QRectF(0, 0, 500, 500),
        segment, "#ffffff", lambda *args: None)
    assert box._corner_at(QPointF(0, 0)) == "tl"
    assert box._corner_at(QPointF(100, 0)) == "t"
    assert box._corner_at(QPointF(200, 50)) == "r"
    assert box._corner_at(QPointF(100, 100)) == "b"
    assert box._corner_at(QPointF(200, 100)) == "br"


def test_box_editor_clamps_to_source(qapp):
    dialog = BoxEditDialog([10, 10, 500, 500], 300, 300)
    dialog.x.setValue(250)
    dialog.y.setValue(250)
    dialog.w.setValue(400)
    dialog.h.setValue(400)
    assert dialog.value() == [250, 250, 50, 50]
    dialog.close()


def test_review_shows_video_frame(qapp):
    source = os.path.abspath("samples/test.mp4")
    project = Project(name="video-review", source_type="anime")
    project.source_files = [source]
    project.segments = [
        Segment(
            id=1,
            visual=Visual(type="clip", file=source, start=0.0, end=1.0),
            source_path=source, source_label="test.mp4",
            analysis="Shot analysis", narration="Shot narration."),
    ]
    dialog = DetectionReviewDialog(project)
    assert "Shot 1/1" in dialog.meta.text()
    assert dialog.view.scene().items()
    dialog.close()
