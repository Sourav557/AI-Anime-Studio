"""Sequence tabs and nested sequence rendering tests."""
from PySide6.QtWidgets import QApplication

from core.editor.model import Timeline, TimelineClip
from core.editor.render import flatten_sequences, render_timeline
from core.project import Project
from ui.components.timeline_editor import TimelineEditorView


def test_sequence_tabs_keep_independent_timelines():
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(project=Project(
        settings={"width": 320, "height": 568, "fps": 15}))
    view.timeline.add(TimelineClip(
        "docs/screenshots/app_running.png", start=0, duration=2,
        track=0, media_type="image", role="video"))
    view._store_active_sequence()
    view.add_sequence()
    assert view.sequence_tabs.count() == 2
    view.sequence_tabs.setCurrentIndex(0)
    assert view.timeline.clips[0].source_path.endswith("app_running.png")
    view.close()
    app.processEvents()


def test_open_nested_sequence_switches_tabs():
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(project=Project(
        settings={"width": 320, "height": 568, "fps": 15}))
    view._store_active_sequence()
    view.add_sequence()
    child_id = view.active_sequence_id
    view._store_active_sequence()
    view.sequence_tabs.setCurrentIndex(0)
    nested = TimelineClip(
        "", start=0, duration=2, track=0, media_type="sequence",
        role="video", name="Child", sequence_id=child_id)
    view.timeline.add(nested)
    view.selected_id = nested.id
    view.open_nested_sequence()
    assert view.active_sequence_id == child_id
    view.close()
    app.processEvents()


def test_per_sequence_output_settings():
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(project=Project(
        settings={"width": 320, "height": 568, "fps": 15}))
    view._store_active_sequence()
    view.add_sequence()
    view.sequence_store[view.active_sequence_id]["settings"] = {
        "width": 1920, "height": 1080, "fps": 30, "crossfade": 0.5,
        "quality_preset": "High (CRF 18)", "encoder": "h264_nvenc",
        "export_presets": {"Fast": {"width": 720, "height": 1280,
                                    "fps": 24, "quality_preset": "Draft",
                                    "encoder": "libx264"}}}
    view._load_sequence(view.active_sequence_id)
    assert view.project.settings["width"] == 1920
    assert view.project.settings["fps"] == 30
    assert view.project.settings["quality_preset"] == "High (CRF 18)"
    assert view.project.settings["encoder"] == "h264_nvenc"
    assert "Fast" in view.project.settings["export_presets"]
    view.sequence_tabs.setCurrentIndex(0)
    assert view.project.settings["width"] == 320
    view.close()
    app.processEvents()


def test_nested_preview_timeline_uses_child_clips():
    app = QApplication.instance() or QApplication([])
    view = TimelineEditorView(project=Project(
        settings={"width": 320, "height": 568, "fps": 15}))
    view._store_active_sequence()
    view.add_sequence()
    child_id = view.active_sequence_id
    view.timeline.add(TimelineClip(
        "docs/screenshots/app_running.png", start=0, duration=2,
        track=0, media_type="image", role="video"))
    view._store_active_sequence()
    view.sequence_tabs.setCurrentIndex(0)
    view.timeline.add(TimelineClip(
        "", start=0, duration=2, track=0, media_type="sequence",
        role="video", sequence_id=child_id))
    view._touch()
    preview = view.preview_timeline()
    assert any(clip.source_path.endswith("app_running.png")
               for clip in preview.clips)
    view.close()
    app.processEvents()


def test_nested_sequence_flattens_and_renders(tmp_path):
    child = Timeline(name="Child")
    child.add(TimelineClip(
        "docs/screenshots/app_running.png", start=0, duration=2,
        track=0, media_type="image", role="video"))
    parent = Timeline(name="Parent")
    parent.add(TimelineClip(
        "", start=1, duration=2, track=0, media_type="sequence",
        role="video", name="Child", sequence_id="child"))
    flattened = flatten_sequences(parent, {"child": child.to_dict()})
    assert len(flattened.clips) == 1
    assert flattened.clips[0].start == 1.0
    assert flattened.clips[0].duration == 2.0
    output = tmp_path / "nested.mp4"
    render_timeline(
        parent, str(output),
        {"width": 320, "height": 568, "fps": 15,
         "quality_preset": "Draft"},
        sequence_map={"child": child.to_dict()})
    assert output.exists()
