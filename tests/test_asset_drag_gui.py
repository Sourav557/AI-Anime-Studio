"""GUI-event tests for asset hover preview and drag/drop."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from core.project import load_project
from ui.components.timeline_editor import (
    LEFT_GUTTER, RULER_H, TimelineEditorView, TRACK_H,
)


def _view(tmp_path):
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(
        project=load_project("acceptance/full_chapter_clean.json"),
        project_path=str(tmp_path / "project.json"),
        theme="dark", embedded=True)
    view.resize(1280, 800)
    view.show()
    app.processEvents()
    return app, view


def test_hover_preview_starts_animation(tmp_path):
    app, view = _view(tmp_path)
    try:
        index = view.asset_workspace.model.index(0, 0)
        asset = index.data(Qt.UserRole)
        preview = asset.file("preview_video")
        assert preview.endswith(".mp4")
        assert __import__("os").path.exists(preview)
        view.asset_workspace._show_preview(index)
        app.processEvents()
        assert view.asset_workspace._preview.isVisible()
    finally:
        view.close()


def test_drop_event_applies_asset(tmp_path):
    app, view = _view(tmp_path)
    try:
        # asset_workspace defaults to the Overlays kind; titles live
        # under their own category now.
        view.asset_workspace.set_kind("title")
        model = view.asset_workspace.model
        index = next(model.index(row, 0) for row in range(model.rowCount())
                     if model.index(row, 0).data(Qt.UserRole).type == "title")
        asset = index.data(Qt.UserRole)
        mime = model.mimeData([index])
        point = QPointF(LEFT_GUTTER + 5 * view.canvas.pps,
                        RULER_H + TRACK_H / 2)
        event = QDropEvent(point, Qt.CopyAction, mime,
                           Qt.LeftButton, Qt.NoModifier)
        before = len(view.timeline.clips)
        view.canvas.dropEvent(event)
        app.processEvents()
        assert len(view.timeline.clips) == before + 1
        assert any(clip.asset_id == asset.id for clip in view.timeline.clips)
    finally:
        view.close()
