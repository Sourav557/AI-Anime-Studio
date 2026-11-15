"""Export preset manager tests."""
from PySide6.QtWidgets import QApplication

from core.editor.presets import (
    append_conflict, conflict_log, load_library, load_presets,
    merge_into_library, merge_presets, prune_conflicts,
    resolve_conflicts, save_library, save_presets, sync_path,
)
from core.project import Project
from ui.components.timeline_editor import (
    ExportDialog, ExportPresetLibraryDialog, TimelineEditorView,
)


def test_named_export_preset_applies_values():
    app = QApplication.instance() or QApplication([])
    presets = {
        "Fast 720": {
            "width": 720, "height": 1280, "fps": 24,
            "quality_preset": "Draft", "encoder": "h264_nvenc",
            "normalize_loudness": True,
        }
    }
    dialog = ExportDialog(
        {"width": 1080, "height": 1920, "fps": 30},
        "out.mp4", presets=presets)
    index = dialog.preset_combo.findData("Fast 720")
    dialog.preset_combo.setCurrentIndex(index)
    values = dialog.values()
    assert values["width"] == 720
    assert values["height"] == 1280
    assert values["fps"] == 24
    assert values["quality_preset"] == "Draft"
    assert values["encoder"] == "h264_nvenc"
    dialog.close()
    app.processEvents()


def test_preset_library_dialog_delete():
    app = QApplication.instance() or QApplication([])
    dialog = ExportPresetLibraryDialog({
        "Fast": {"width": 720, "height": 1280, "fps": 24},
        "Slow": {"width": 1080, "height": 1920, "fps": 30},
    })
    dialog.list.setCurrentRow(0)
    dialog._delete()
    assert len(dialog.values()) == 1
    dialog.close()
    app.processEvents()


def test_preset_library_roundtrip(tmp_path):
    path = tmp_path / "presets.json"
    presets = {"Fast": {"width": 720, "height": 1280}}
    save_presets(str(path), presets)
    assert load_presets(str(path)) == presets


def test_merge_library_preserves_other_sessions(tmp_path):
    path = tmp_path / "shared.json"
    save_library({
        "Other": {"width": 1},
        "Deleted": {"width": 2},
    }, str(path))
    merged, saved = merge_into_library(
        {"Local": {"width": 3}}, {"Deleted"}, path=str(path))
    assert saved is True
    assert "Other" in merged
    assert "Local" in merged
    assert "Deleted" not in merged
    assert load_library(str(path)) == merged


def test_conflict_resolution_and_pruning():
    current = {"Fast": {"width": 720}, "Slow": {"width": 1}}
    incoming = {"Fast": {"width": 1080}}
    local = resolve_conflicts(current, incoming, {"Fast": "local"})
    assert local["Fast"]["width"] == 720
    remote = resolve_conflicts(current, incoming, {"Fast": "remote"})
    assert remote["Fast"]["width"] == 1080
    both = resolve_conflicts(current, incoming, {"Fast": "both"})
    assert both["Fast (local)"]["width"] == 720
    clean, removed = prune_conflicts(both)
    assert "Fast (local)" not in clean
    assert removed == ["Fast (local)"]


def test_conflict_log_roundtrip(tmp_path):
    project = tmp_path / "project.json"
    append_conflict(str(project), "Fast", "both", "Fast (local)")
    items = conflict_log(str(project))
    assert items[0]["name"] == "Fast"
    assert items[0]["mode"] == "both"


def test_preset_conflict_keeps_local_copy():
    merged, conflicts = merge_presets(
        {"Fast": {"width": 720}},
        {"Fast": {"width": 1080}})
    assert merged["Fast"]["width"] == 1080
    assert merged["Fast (local)"]["width"] == 720
    assert conflicts == [("Fast", "Fast (local)")]


def test_prune_conflicts_is_undoable(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    app = QApplication.instance() or QApplication([])
    dialog = ExportPresetLibraryDialog({
        "Fast": {"width": 1},
        "Fast (local)": {"width": 2},
    })
    dialog._prune_conflicts()
    assert "Fast (local)" not in dialog.values()
    assert "Fast (local)" in dialog._pruned_backup
    dialog._undo_prune()
    assert "Fast (local)" in dialog.values()
    dialog.close()
    app.processEvents()


def test_sync_watcher_loads_shared_presets(tmp_path):
    app = QApplication.instance() or QApplication([])
    project_path = tmp_path / "project.json"
    view = TimelineEditorView(
        Project(settings={"preset_sync_dir": str(tmp_path)}),
        str(project_path))
    save_presets(sync_path(str(tmp_path)),
                 {"Remote": {"width": 720}})
    view._poll_preset_sync()
    assert view.project.settings["export_presets"]["Remote"]["width"] == 720
    view.shutdown()
    view.close()
    app.processEvents()


def test_sync_folder_roundtrip(tmp_path):
    sync = sync_path(str(tmp_path))
    save_presets(sync, {"Cloud": {"width": 4}})
    merged, saved = merge_into_library(
        {"Local": {"width": 5}}, path=str(tmp_path / "local.json"),
        extra=sync)
    assert saved is True
    assert "Cloud" in merged
    assert "Local" in load_library(sync)


def test_shared_library_roundtrip(tmp_path):
    path = tmp_path / "shared.json"
    presets = {"Shared": {"width": 1920, "height": 1080}}
    assert save_library(presets, str(path)) is True
    assert load_library(str(path)) == presets
