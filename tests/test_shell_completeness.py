"""M3 shell completeness: startup cards, menus, preferences, project
settings, shortcuts, context-menu actions, relink, mismatch,
adjustment layer and compound clips."""
import os
import sys

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from core.editor.model import Timeline, TimelineClip
from core.editor.shell import (
    apply_aspect_mode, apply_project_relink, expand_compound,
    make_adjustment_clip, make_compound, match_project_to_media,
    mismatch_decision, project_missing_files,
)
from core.preferences import (
    apply_to_project_settings, clear_cache, directory_size,
    load_preferences, save_preferences,
)
from core.project import Project, Segment, Visual, Audio


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


# ------------------------------------------------------------ startup
def test_aspect_mode_choice_sets_settings():
    settings = {}
    apply_aspect_mode(settings, "9:16", "shorts")
    assert settings["aspect_ratio"] == "9:16"
    assert (settings["width"], settings["height"]) == (1080, 1920)
    assert settings["resolution"] == "1080x1920"
    assert settings["workflow_mode"] == "shorts"
    apply_aspect_mode(settings, "4:3", "manual")
    assert (settings["width"], settings["height"]) == (1440, 1080)
    assert settings["workflow_mode"] == "manual"
    # Unknown values never corrupt settings.
    apply_aspect_mode(settings, "21:9", "bogus")
    assert settings["aspect_ratio"] == "4:3"
    assert settings["workflow_mode"] == "manual"


def test_home_aspect_mode_cards_sync(qapp):
    from ui.components.home_view import HomeView
    home = HomeView()
    assert set(home.aspect_cards) == {"16:9", "9:16", "1:1", "4:3"}
    assert set(home.mode_cards) == {"auto_recap", "shorts", "manual"}
    home.select_aspect("1:1")
    assert home.selected_aspect == "1:1"
    home.select_mode("shorts")
    assert home.selected_type == "shorts"
    assert home.selected_aspect == "9:16"
    home.select_mode("manual")
    assert home.selected_type == "video"
    assert home.selected_mode == "manual"
    home.select_type("comic")
    assert home.selected_mode == "manual"
    home.close()


def test_new_project_dialog_carries_aspect_and_mode(qapp, tmp_path):
    from ui.dialogs.new_project import NewProjectDialog
    dialog = NewProjectDialog(default_aspect="4:3",
                              default_mode="manual")
    assert dialog.selected_aspect == "4:3"
    assert dialog.resolution_combo.currentData() == (1440, 1080, "4:3")
    dialog.name_edit.setText("Shell Project")
    dialog.location_edit.setText(str(tmp_path))
    dialog.accept()
    config = dialog.config()
    assert config["settings"]["aspect_ratio"] == "4:3"
    assert config["settings"]["width"] == 1440
    assert config["settings"]["workflow_mode"] == "manual"
    dialog.close()


def test_recents_search_and_grid_list_toggle(qapp, tmp_path):
    import json
    from ui.components.home_view import HomeView, ProjectCard, ProjectRow
    paths = []
    for name in ("Alpha Recap", "Beta Shorts"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({
            "name": name, "source_type": "anime",
            "source_files": ["x.mp4"], "segments": [],
            "settings": {"project_type": "video"}}), encoding="utf-8")
        paths.append(str(path))
    home = HomeView()
    home.set_recent(paths)
    home.set_recent_view("list", persist=False)
    assert len(home.findChildren(ProjectRow)) == 2
    home.set_recent_view("grid", persist=False)
    assert home.recent_view == "grid"
    assert len(home.findChildren(ProjectCard)) == 2
    home.search.setText("alpha")
    qapp.processEvents()
    cards = home.findChildren(ProjectCard)
    assert len(cards) == 1
    assert cards[0].info["name"] == "Alpha Recap"
    home.search.setText("no-such-project")
    qapp.processEvents()
    assert home.findChildren(ProjectCard) == []
    home.close()


# --------------------------------------------------------------- menus
def test_menu_bar_structure_and_enabled_state(qapp):
    from ui.components.editor_menu import EditorMenuBar
    menu = EditorMenuBar()
    titles = [action.text() for action in menu.actions()]
    assert titles == ["&File", "&Edit", "&Tools", "&View", "&Help"]
    for key in ("file.new", "file.open", "file.save", "file.import",
                "export.video", "file.preferences", "project.settings",
                "edit.undo", "edit.split", "edit.ripple_delete",
                "edit.auto_edit", "edit.adjustment", "edit.compound",
                "tools.transitions", "tools.titles", "tools.captions",
                "tools.effects", "tools.audio", "tools.color",
                "tools.speed", "view.zoom_fit", "view.snap",
                "view.theme", "help.shortcuts", "help.about"):
        assert menu.action_for(key) is not None, key
    # Undo/redo start disabled; snap is a checked toggle.
    assert not menu.action_for("edit.undo").isEnabled()
    assert not menu.action_for("edit.redo").isEnabled()
    menu.set_undo_enabled(True, False)
    assert menu.action_for("edit.undo").isEnabled()
    assert menu.action_for("view.snap").isCheckable()
    assert menu.action_for("view.snap").isChecked()
    menu.set_snap_checked(False)
    assert not menu.action_for("view.snap").isChecked()
    # Real shortcuts on real actions.
    assert menu.action_for("file.save").shortcut().toString() == "Ctrl+S"
    assert menu.action_for(
        "file.preferences").shortcut().toString() == "Ctrl+,"
    menu.close()


# --------------------------------------------------------- preferences
def test_preferences_round_trip_and_secret_exclusion(tmp_path):
    path = str(tmp_path / "preferences.json")
    prefs = load_preferences(path)
    assert prefs["llm"] == "ollama"  # free/local default
    prefs.update({"theme": "light", "snap_enabled": False,
                  "proxy_width": 720, "projects_dir": "/tmp/projects",
                  "openai_key": "sk-should-not-persist"})
    save_preferences(prefs, path)
    raw = open(path, encoding="utf-8").read()
    assert "sk-should-not-persist" not in raw
    loaded = load_preferences(path)
    assert loaded["theme"] == "light"
    assert loaded["snap_enabled"] is False
    assert loaded["proxy_width"] == 720
    assert "openai_key" not in loaded
    settings = {}
    apply_to_project_settings(loaded, settings)
    assert settings["snap_enabled"] is False
    assert settings["proxy_width"] == 720


def test_preferences_dialog_values(qapp):
    from core.preferences import DEFAULTS
    from ui.dialogs.shell_dialogs import PreferencesDialog
    dialog = PreferencesDialog(dict(DEFAULTS), {"llm": "ollama"},
                               cache_bytes=5 * 1048576)
    assert dialog.SECTIONS == ("General", "Providers", "Folders",
                               "Editing", "Cache", "Performance")
    dialog.show_section("Providers")
    assert dialog.stack.currentIndex() == 1
    dialog.show_section("Performance")
    assert dialog.stack.currentIndex() == 5
    dialog.snap_check.setChecked(False)
    dialog.key_edits["openai_key"].setText("sk-test")
    prefs, keys = dialog.values()
    assert prefs["snap_enabled"] is False
    assert keys["openai_key"] == "sk-test"
    assert "openai_key" not in prefs
    dialog.close()


def test_cache_clear(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "blob.bin").write_bytes(b"x" * 2048)
    prefs = {"cache_dir": str(cache)}
    assert directory_size(str(cache)) == 2048
    freed = clear_cache(prefs)
    assert freed == 2048
    assert directory_size(str(cache)) == 0
    assert cache.is_dir()  # folder itself survives


# ----------------------------------------------------- project settings
def test_project_settings_dialog_apply(qapp):
    from ui.dialogs.shell_dialogs import ProjectSettingsDialog
    dialog = ProjectSettingsDialog(
        {"width": 1920, "height": 1080, "aspect_ratio": "16:9",
         "fps": 30, "quality_preset": "Standard (1080p)"})
    dialog._select_aspect("9:16")
    values = dialog.values()
    assert values["aspect_ratio"] == "9:16"
    assert (values["width"], values["height"]) == (1080, 1920)
    assert values["fps"] == 30
    dialog.close()


# ------------------------------------------------------------ shortcuts
def test_shortcuts_registry_matches_implemented_bindings():
    from ui.dialogs.shell_dialogs import SHORTCUTS, filter_shortcuts
    groups = [group for group, _rows in SHORTCUTS]
    assert groups == ["File", "Edit", "Timeline", "Playback", "View"]
    keys = {key for _group, rows in SHORTCUTS for key, _a in rows}
    # Spot-check bindings that exist in timeline_editor/main/menu code.
    for expected in ("S", "Ctrl+K", "Q / W", "I / O", "Alt+X", "\\",
                     "Shift+\\", "Ctrl+Mouse wheel", "Space",
                     "J / K / L", "Ctrl+Z", "Shift+Delete", "Ctrl+,"):
        assert expected in keys, expected
    matched = filter_shortcuts("split")
    flat = [action for _g, rows in matched for _k, action in rows]
    assert any("Split" in action for action in flat)
    assert filter_shortcuts("zzz-no-match") == []


def test_shortcuts_dialog_search_filters(qapp):
    from ui.dialogs.shell_dialogs import ShortcutsDialog
    dialog = ShortcutsDialog()
    total = dialog.list.count()
    assert total > 30
    dialog.search.setText("ripple")
    qapp.processEvents()
    assert 0 < dialog.list.count() < total
    dialog.close()


# --------------------------------------------------------------- relink
def test_relink_matching_logic(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    (media / "clip.mp4").write_bytes(b"x")
    project = Project(name="t", source_files=["old/clip.mp4",
                                              "old/gone.mp4"])
    project.segments = [Segment(
        id=1, visual=Visual(file="old/clip.mp4"),
        audio=Audio(file="old/voice.wav"))]
    missing = project_missing_files(project)
    assert set(missing) == {"old/clip.mp4", "old/gone.mp4",
                            "old/voice.wav"}
    from core.editor.relink import build_mapping
    mapping = build_mapping(missing, str(media))
    assert mapping == {"old/clip.mp4": str(media / "clip.mp4")}
    changed = apply_project_relink(project, mapping)
    assert changed == 2  # source list + segment visual
    assert project.source_files[0] == str(media / "clip.mp4")
    assert project.segments[0].visual.file == str(media / "clip.mp4")


def test_relink_dialog_folder_and_skip(qapp, tmp_path):
    from ui.dialogs.shell_dialogs import RelinkDialog
    (tmp_path / "a.mp4").write_bytes(b"x")
    dialog = RelinkDialog(["old/a.mp4", "old/b.mp4"])
    mapping = dialog.apply_folder(str(tmp_path))
    assert mapping == {"old/a.mp4": str(tmp_path / "a.mp4")}
    assert "1 relinked, 1 still offline" in dialog.status.text()
    dialog.reject()  # Keep offline
    assert dialog.result() == QDialog.Rejected
    dialog.close()


# ------------------------------------------------------------- mismatch
def test_mismatch_decision_logic():
    assert mismatch_decision(1920, 1080, 1920, 1080) == "none"
    assert mismatch_decision(1920, 1080, 1080, 1920) == "prompt"
    assert mismatch_decision(1920, 1080, 1280, 720) == "prompt"
    assert mismatch_decision(1920, 1080, 1080, 1920, "keep") == "keep"
    assert mismatch_decision(1920, 1080, 1080, 1920, "match") == "match"
    assert mismatch_decision(1920, 1080, 0, 0) == "none"
    settings = {"width": 1920, "height": 1080, "aspect_ratio": "16:9"}
    match_project_to_media(settings, 1080, 1920, 29.97)
    assert settings["aspect_ratio"] == "9:16"
    assert settings["fps"] == 30
    match_project_to_media(settings, 1919, 1079)
    assert settings["width"] % 2 == 0 and settings["height"] % 2 == 0


# ---------------------------------------------- adjustment and compound
def test_adjustment_clip_and_grade_chain():
    from core.editor.shell import adjustment_grade_chain
    layer = make_adjustment_clip(2.0, 3.0, track=1)
    assert layer.role == "adjustment"
    assert layer.source_path == ""
    timeline = Timeline()
    timeline.add(layer)
    assert timeline.missing_media() == []
    # Adjustment layers cannot be dragged onto base/audio/caption rows.
    assert Timeline.allowed_track(layer, 0) == 1
    assert Timeline.allowed_track(layer, 2) == 1
    assert Timeline.allowed_track(layer, 4) == 4
    chain = adjustment_grade_chain(layer, 1920, 1080, 2.0, 5.0)
    assert "eq=" in chain
    assert "enable='between(t,2.000,5.000)'" in chain
    # Non-color effects never leak into the grade chain.
    layer.effects["shake"] = 1.0
    assert "crop=" not in adjustment_grade_chain(
        layer, 1920, 1080, 2.0, 5.0)


def test_compound_round_trip_and_flatten():
    clips = [
        TimelineClip("a.mp4", 2.0, 3.0, track=0, name="A"),
        TimelineClip("b.wav", 2.0, 3.0, track=2, role="audio",
                     media_type="audio", name="Narration"),
        TimelineClip("c.mp4", 5.0, 2.0, track=0, name="C"),
    ]
    child_data, compound = make_compound(clips, "Compound 1", "seqX")
    assert compound.media_type == "sequence"
    assert (compound.start, compound.duration, compound.track) == (
        2.0, 5.0, 0)
    expanded = expand_compound(compound, child_data)
    assert [(c.name, c.start, c.duration, c.track)
            for c in expanded] == [
                ("A", 2.0, 3.0, 0), ("C", 5.0, 2.0, 0),
                ("Narration", 2.0, 3.0, 2)]
    from core.editor.render import flatten_sequences
    timeline = Timeline()
    timeline.add(compound)
    flat = flatten_sequences(timeline, {"seqX": child_data})
    assert sorted(c.name for c in flat.clips) == [
        "A", "C", "Narration"]


def test_adjustment_and_compound_in_editor(qapp):
    from ui.components.timeline_editor import TimelineEditorView
    project = Project(name="t")
    project.settings.update({"width": 1920, "height": 1080, "fps": 30})
    view = TimelineEditorView(project=project)
    view.timeline.clips = [
        TimelineClip("a.mp4", 0.0, 4.0, track=0, name="A"),
        TimelineClip("b.mp4", 4.0, 4.0, track=0, name="B"),
    ]
    view.canvas.set_timeline(view.timeline)
    view.selected_id = view.timeline.clips[0].id
    view.canvas.selected_ids = {view.selected_id}
    layer = view.add_adjustment_layer()
    assert layer is not None and layer.role == "adjustment"
    # Inspector Color tab is enabled and selected for the layer.
    assert view.inspector_tabs.isTabEnabled(1)
    assert view.inspector_tabs.currentIndex() == 1
    # Compound the two picture clips.
    picture = [c for c in view.timeline.clips if c.role == "video"]
    view.canvas.selected_ids = {c.id for c in picture}
    view.selected_id = picture[0].id
    compound = view.create_compound_clip()
    assert compound is not None
    assert compound.sequence_id in view.sequence_store
    view.selected_id = compound.id
    expanded = view.expand_compound_clip()
    assert sorted(c.name for c in expanded) == ["A", "B"]
    view.close()
    qapp.processEvents()


def test_context_menu_actions_wired(qapp):
    """Canvas action strings route to real editor operations."""
    from ui.components.timeline_editor import TimelineEditorView
    project = Project(name="t")
    project.settings.update({"width": 1920, "height": 1080, "fps": 30})
    view = TimelineEditorView(project=project)
    view.timeline.clips = [
        TimelineClip("a.mp4", 0.0, 4.0, track=0, name="A"),
        TimelineClip("b.mp4", 4.0, 4.0, track=0, name="B"),
    ]
    view.canvas.set_timeline(view.timeline)
    view.selected_id = view.timeline.clips[1].id
    view.canvas.selected_ids = {view.selected_id}
    view._on_canvas_action("transition_style:wipeleft")
    clip = view.timeline.find(view.selected_id)
    assert clip.transition_style == "wipeleft"
    view._on_canvas_action("speed:2.0")
    assert clip.speed == 2.0
    assert clip.duration == pytest.approx(2.0)
    view._on_canvas_action("open_library:effect")
    assert view.left_tabs.tabText(
        view.left_tabs.currentIndex()) == "Effects"
    view._on_canvas_action("zoom_fit")  # must not raise
    view.close()
    qapp.processEvents()


def test_adjustment_layer_changes_rendered_frame(tmp_path):
    """Export proof: adjustment grade reaches ffmpeg output pixels."""
    import subprocess

    from core.editor.render import render_timeline
    from core.editor.shell import make_adjustment_clip
    from core.ffmpeg_utils import tool_path

    image = os.path.abspath("samples/panels/001_panel_1.jpg")
    settings = {"width": 320, "height": 180, "fps": 10,
                "quality_preset": "Draft"}

    def render(name, with_adjustment):
        timeline = Timeline(clips=[
            TimelineClip(image, 0.0, 1.0, track=0, media_type="image")])
        if with_adjustment:
            layer = make_adjustment_clip(0.0, 1.0)
            layer.effects.update({"brightness": 0.45, "saturation": 1.0,
                                  "contrast": 1.0})
            timeline.add(layer)
        output = tmp_path / name
        render_timeline(timeline, str(output), dict(settings))
        frame = tmp_path / (name + ".png")
        subprocess.run(
            [tool_path("ffmpeg"), "-y", "-v", "error", "-i", str(output),
             "-frames:v", "1", str(frame)], check=True)
        from PIL import Image
        pixels = Image.open(frame).convert("L")
        data = list(pixels.getdata())
        return sum(data) / len(data)

    plain = render("plain.mp4", False)
    graded = render("graded.mp4", True)
    assert graded > plain + 20
