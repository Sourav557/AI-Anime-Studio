"""Source monitor insert/overwrite editing tests."""
import os

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from core.editor.bin_history import (
    append, entries, latest, pop_latest, restore_at,
)
from core.editor.settings_history import (
    append as append_settings, append_entries as append_settings_entries,
    entries as settings_entries, export_entries as export_settings_entries,
    import_entries as import_settings_entries,
    restore_at as restore_settings,
)
from core.editor.model import TimelineClip
from core.project import Project
from ui.components.timeline_editor import MediaBin, TimelineEditorView


def _view(duration=4):
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(project=Project(
        settings={"width": 320, "height": 568, "fps": 30}))
    view.timeline.add(TimelineClip(
        "docs/screenshots/app_running.png", start=0, duration=duration,
        track=0, media_type="image", role="video"))
    view.canvas.set_timeline(view.timeline)
    return app, view


def test_source_mark_in_out_controls_duration():
    app, view = _view()
    view.canvas.playhead = 0.0
    view.source_edit(
        "docs/screenshots/main_workspace.png", "overwrite", 1.0, 3.0)
    source = next(
        clip for clip in view.timeline.clips
        if clip.source_path.endswith("main_workspace.png"))
    assert source.in_point == 1.0
    assert source.duration == 2.0
    view.close()
    app.processEvents()


def test_paused_frame_composites_caption():
    app, view = _view()
    view.timeline.add(TimelineClip(
        "", start=0.5, duration=2.0, track=3, media_type="caption",
        role="caption", text="Visible caption"))
    view.canvas.set_timeline(view.timeline)
    image = QImage(320, 568, QImage.Format_RGB888)
    image.fill(QColor("#ffffff"))
    out = view._compose_stream_frame(image, 1.0, view.timeline)
    assert out.pixelColor(out.width() // 2, out.height() - 6).value() < 250
    view.close()
    app.processEvents()


def test_bin_unused_filter():
    app = QApplication.instance() or QApplication([])
    media = MediaBin()
    media.add_media("docs/screenshots/app_running.png")
    media.add_media("docs/screenshots/main_workspace.png")
    media.set_used({os.path.abspath("docs/screenshots/app_running.png")})
    media.set_filter("unused")
    hidden = [media.item(i).isHidden() for i in range(media.count())]
    assert hidden.count(True) == 1
    media.close()
    app.processEvents()


def test_caption_list_and_user_bins():
    app, view = _view()
    view.timeline.add(TimelineClip(
        "", start=0.5, duration=2.0, track=3, media_type="caption",
        role="caption", text="A caption"))
    view.refresh_caption_list()
    assert view.caption_list.count() == 1
    view.project.settings["media_bins_order"] = ["Selects"]
    view.refresh_bin_combo()
    image = os.path.abspath("docs/screenshots/main_workspace.png")
    view.media_bin.add_media(image)
    view.assign_media_bin(image, "Selects")
    index = view.bin_combo.findData("Selects")
    view.bin_combo.setCurrentIndex(index)
    assert view.media_bin.bin_filter == "Selects"
    view.close()
    app.processEvents()


def test_hierarchical_bin_tree():
    app, view = _view()
    view.project.settings["media_bins_order"] = ["Parent/Child"]
    view.refresh_bin_combo()
    assert view.bin_list.topLevelItemCount() == 2
    parent = view.bin_list.topLevelItem(1)
    assert parent.text(0) == "Parent"
    assert parent.childCount() == 1
    assert parent.child(0).text(0) == "Child"
    view.close()
    app.processEvents()


def test_bin_rename_and_delete_moves_media():
    app, view = _view()
    view.project.settings["media_bins_order"] = [
        "Parent", "Parent/Child"]
    image = os.path.abspath("docs/screenshots/main_workspace.png")
    view.project.settings["media_bins"] = {image: "Parent/Child"}
    view.rename_bin_path("Parent", "Renamed")
    assert "Renamed/Child" in view.project.settings["media_bins_order"]
    assert view.project.settings["media_bins"][image] == "Renamed/Child"
    view.delete_bin_path("Renamed")
    assert view.project.settings["media_bins_order"] == []
    assert image not in view.project.settings["media_bins"]
    view.close()
    app.processEvents()


def test_bin_assignment_is_undoable():
    app, view = _view()
    view.project.settings["media_bins_order"] = ["Selects"]
    view.refresh_bin_combo()
    image = os.path.abspath("docs/screenshots/main_workspace.png")
    view.assign_media_bin(image, "Selects")
    assert view.project.settings["media_bins"][image] == "Selects"
    view.undo()
    assert image not in view.project.settings.get("media_bins", {})
    view.redo()
    assert view.project.settings["media_bins"][image] == "Selects"
    view.close()
    app.processEvents()


def test_bin_history_roundtrip(tmp_path):
    project = tmp_path / "project.json"
    before = {"media_bins": {}, "media_bins_order": []}
    after = {"media_bins": {"clip": "Selects"},
             "media_bins_order": ["Selects"]}
    append(str(project), "Assign media bin", before, after)
    entry = latest(str(project))
    assert entry["action"] == "Assign media bin"
    assert entry["after"]["media_bins_order"] == ["Selects"]
    popped = pop_latest(str(project))
    assert popped["action"] == "Assign media bin"
    assert latest(str(project)) is None


def test_bin_history_restore_at_point(tmp_path):
    project = tmp_path / "project.json"
    for index in range(3):
        append(
            str(project), f"Action {index}",
            {"media_bins": {}, "media_bins_order": []},
            {"media_bins": {}, "media_bins_order": [str(index)]})
    assert len(entries(str(project))) == 3
    entry = restore_at(str(project), 1)
    assert entry["action"] == "Action 1"
    assert len(entries(str(project))) == 1


def test_settings_history_filters_secrets(tmp_path):
    project = tmp_path / "project.json"
    append_settings(
        str(project), "Change",
        {"width": 320, "api_key": "secret"},
        {"width": 1920, "api_key": "secret"})
    entry = settings_entries(str(project))[0]
    assert "width" in entry["after"]
    assert "api_key" not in entry["after"]
    restored = restore_settings(str(project), 0)
    assert restored["before"]["width"] == 320
    assert settings_entries(str(project)) == []


def test_settings_history_export_import(tmp_path):
    project = tmp_path / "project.json"
    archive = tmp_path / "history.json"
    append_settings(
        str(project), "Change", {"width": 10}, {"width": 20})
    export_settings_entries(archive, settings_entries(str(project)))
    imported = import_settings_entries(str(archive))
    assert imported[0]["after"]["width"] == 20
    assert append_settings_entries(str(project), imported) == 1
    assert len(settings_entries(str(project))) == 2


def test_insert_source_shifts_later_footage():
    app, view = _view()
    view.canvas.playhead = 2.0
    view.source_edit("docs/screenshots/main_workspace.png", "insert")
    spans = sorted((clip.start, clip.end) for clip in view.timeline.clips)
    assert (0.0, 2.0) in spans
    assert (2.0, 7.0) in spans
    assert (7.0, 9.0) in spans
    view.close()
    app.processEvents()


def test_overwrite_source_trims_both_edges():
    app, view = _view(duration=8)
    view.canvas.playhead = 1.0
    view.source_edit("docs/screenshots/main_workspace.png", "overwrite")
    spans = sorted((clip.start, clip.end) for clip in view.timeline.clips)
    assert (0.0, 1.0) in spans
    assert (1.0, 6.0) in spans
    assert (6.0, 8.0) in spans
    view.close()
    app.processEvents()
