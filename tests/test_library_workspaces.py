"""M1 library workspaces: preset registries, apply paths, render strings.

Pure-model tests first; one offscreen GUI test for the shared
LibraryPanel (search/category/drag mime) and editor integration.
"""
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.editor import library_presets as lib
from core.editor.model import Timeline, TimelineClip
from core.editor.render import _write_captions
from core.project import Segment
from core.render.long_video import _effect_filters
from core.render.transitions import TRANSITIONS


def _timeline():
    tl = Timeline()
    for i in range(3):
        tl.add(TimelineClip(f"s{i}.png", start=i * 4, duration=4,
                            track=0, media_type="image",
                            name=f"Scene {i + 1}"))
    tl.add(TimelineClip("", start=0, duration=4, track=3,
                        media_type="caption", role="caption",
                        text="the gate finally opens"))
    return tl


# -- registries -----------------------------------------------------------

def test_transition_presets_cover_registry_and_categories():
    styles = [p.params["style"] for p in lib.TRANSITION_PRESETS]
    assert sorted(styles) == sorted(TRANSITIONS)
    assert len(styles) == len(set(styles))
    assert set(lib.categories_for(lib.TRANSITION_PRESETS)) == {
        "Basic", "Motion", "Reveal", "Scene"}
    for preset in lib.TRANSITION_PRESETS:
        assert preset.id == f"transition:{preset.params['style']}"
        assert preset.description


def test_title_caption_effect_registries_valid():
    names = {p.name for p in lib.TITLE_PRESETS}
    assert {"Hook Title", "Chapter Card", "Lower-Third",
            "Spoiler Warning", "Cliffhanger Card",
            "Subscribe Outro"} <= names
    for preset in lib.TITLE_PRESETS:
        assert preset.params["text"]
        assert preset.params["position"] in (
            "top", "center", "bottom", "lower-left")
        assert preset.params["animation"] in (
            "fade", "pop", "slide-up")
    caption_ids = {p.id for p in lib.CAPTION_PRESETS}
    assert {"caption:karaoke", "caption:pop", "caption:boxed",
            "caption:minimal", "caption:bold-outline"} <= caption_ids
    effect_ids = {p.id for p in lib.EFFECT_PRESETS}
    assert {"effect:color-pop", "effect:vignette", "effect:shake",
            "effect:zoom-punch", "effect:blurred-bg", "effect:bw",
            "effect:warm", "effect:cool"} <= effect_ids
    all_ids = [p.id for kind in ("transition", "title", "caption",
                                 "effect")
               for p in lib.presets_for(kind)]
    assert len(all_ids) == len(set(all_ids))


def test_audio_presets_only_real_files_plus_honest_slot():
    presets = lib.audio_presets()
    slot = presets[0]
    assert slot.id == "audio:user-bgm"
    assert slot.params["path"] == ""
    assert "Add your file" in slot.subtitle
    real = presets[1:]
    assert real, "bundled audio should be found"
    for preset in real:
        assert os.path.exists(preset.params["path"]), preset.id
    categories = set(lib.categories_for(presets))
    assert "Music" in categories
    music = [p for p in real if p.category == "Music"]
    assert music and all(p.params["duck"] for p in music)
    assert all(p.params["bus"] == "music" for p in music)


def test_search_filter_and_sort():
    rows = lib.filter_presets(lib.TRANSITION_PRESETS, query="slide")
    assert {p.params["style"] for p in rows} == {
        "slideleft", "slideright", "slideup", "slidedown",
        "whip"}  # whip-pan description mentions slide
    rows = lib.filter_presets(lib.TRANSITION_PRESETS, category="Scene")
    assert {p.params["style"] for p in rows} == {"fadeblack", "dipblack"}
    rows = lib.filter_presets(lib.EFFECT_PRESETS, query="warm grade")
    assert [p.id for p in rows] == ["effect:warm"]
    rows = lib.filter_presets(lib.TITLE_PRESETS, sort="name")
    assert [p.name for p in rows] == sorted(p.name for p in rows)
    assert lib.filter_presets(lib.TITLE_PRESETS, query="zzzz") == []


# -- apply paths ------------------------------------------------------------

def test_apply_transition_to_boundary_by_drop_and_selection():
    tl = _timeline()
    preset = lib.find_preset("transition:zoomin")
    clip = lib.apply_transition(tl, preset, duration=0.6, at_time=7.8)
    assert clip.name == "Scene 3"  # nearest boundary is at 8s
    assert clip.transition_style == "zoomin"
    assert clip.transition == 0.6
    first = lib.base_clips(tl)[0]
    clip = lib.apply_transition(
        tl, lib.find_preset("transition:dissolve"),
        selected_id=first.id)
    assert clip.name == "Scene 2"  # first clip -> next boundary
    clip = lib.apply_transition(
        tl, lib.find_preset("transition:cut"), duration=0.9,
        at_time=4.0)
    assert clip.transition == 0.0 and clip.transition_style == "cut"
    assert lib.apply_transition(Timeline(), preset) is None


def test_title_clip_creation_and_style():
    preset = lib.find_preset("title:lower-third")
    clip = lib.create_title_clip(preset, 5.0, text="Kael arrives")
    assert clip.track == 3 and clip.role == "caption"
    assert clip.start == 5.0 and clip.text == "Kael arrives"
    style = clip.effects["title_style"]
    assert style["position"] == "lower-left"
    assert style["animation"] == "slide-up"
    assert style["color"].startswith("#")
    assert clip.effects["library_preset"] == "title:lower-third"
    round_trip = TimelineClip.from_dict(clip.to_dict())
    assert round_trip.effects["title_style"]["preset"] == (
        "title:lower-third")


def test_caption_style_apply_to_settings():
    settings = {}
    style = lib.apply_caption_style(
        settings, lib.find_preset("caption:karaoke"))
    assert settings["caption_style"] is style
    assert style["preset"] == "caption:karaoke"
    assert style["animation"] == "karaoke"
    assert style["highlight"].startswith("#")


def test_effect_apply_and_render_filter_strings():
    tl = _timeline()
    clip = lib.base_clips(tl)[1]
    lib.apply_effect(clip, lib.find_preset("effect:color-pop"))
    lib.apply_effect(clip, lib.find_preset("effect:vignette"))
    assert clip.effects["saturation"] == 1.35
    assert clip.effects["library_effects"] == [
        "effect:color-pop", "effect:vignette"]
    filters = _effect_filters(
        Segment(id=1, analysis_data={"effects": clip.effects}),
        clip.duration, 1280, 720)
    assert "eq=" in filters and "saturation=1.350" in filters
    assert "vignette=angle=" in filters

    shake = _effect_filters(
        Segment(id=1, analysis_data={"effects": {"shake": 1.0}}),
        4.0, 1280, 720)
    assert "crop=iw-24:ih-24" in shake and "scale=1280:720" in shake
    zoom = _effect_filters(
        Segment(id=1, analysis_data={"effects": {"zoom_punch": 0.18}}),
        4.0, 1280, 720)
    assert "crop=w=" in zoom and "scale=1280:720" in zoom
    bw = _effect_filters(
        Segment(id=1, analysis_data={
            "effects": {"saturation": 0.0, "contrast": 1.08}}), 4.0)
    assert "saturation=0.000" in bw
    warm = _effect_filters(
        Segment(id=1, analysis_data={"effects": {"temperature": 0.8}}),
        4.0)
    assert "colorbalance=" in warm


def test_audio_clip_creation_ducking_and_bus():
    music = next(p for p in lib.audio_presets()
                 if p.category == "Music" and p.params["path"])
    clip = lib.create_audio_clip(music, 2.0, 30.0)
    assert clip.track == 2 and clip.role == "audio"
    assert clip.audio_bus == "music" and clip.duck is True
    assert clip.volume == 0.18
    assert os.path.exists(clip.source_path)


def test_caption_ass_honors_library_styles(tmp_path):
    tl = _timeline()
    title = lib.create_title_clip(
        lib.find_preset("title:hook"), 0.5, text="The gate opens")
    clips = [c for c in tl.clips if c.role == "caption"] + [title]

    karaoke = tmp_path / "karaoke.ass"
    settings = {}
    lib.apply_caption_style(settings, lib.find_preset("caption:karaoke"))
    _write_captions(clips, str(karaoke), 1280, 720,
                    settings["caption_style"])
    text = karaoke.read_text()
    assert r"{\k" in text                      # karaoke word timing
    assert r"\fad(60,160)" in text             # hook title pop
    assert "The gate opens" in text

    boxed = tmp_path / "boxed.ass"
    lib.apply_caption_style(settings, lib.find_preset("caption:boxed"))
    _write_captions(clips, str(boxed), 1280, 720,
                    settings["caption_style"])
    style_line = next(line for line in boxed.read_text().splitlines()
                      if line.startswith("Style:"))
    assert ",3,8,0," in style_line             # BorderStyle 3, outline 8

    pop = tmp_path / "pop.ass"
    lib.apply_caption_style(settings, lib.find_preset("caption:pop"))
    _write_captions(clips, str(pop), 1280, 720,
                    settings["caption_style"])
    assert r"\fscx60\fscy60" in pop.read_text()


# -- GUI: shared panel + editor integration --------------------------------

def test_library_panel_search_drag_and_editor_apply(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from ui.components.library_panel import LibraryPanel, preset_thumbnail
    from ui.components.timeline_editor import TimelineEditorView

    panel = LibraryPanel("Transitions", lib.TRANSITION_PRESETS)
    assert len(panel.visible_presets()) == len(lib.TRANSITION_PRESETS)
    panel.search.setText("wipe")
    app.processEvents()
    assert {p.params["style"] for p in panel.visible_presets()} == {
        "wipeleft", "wiperight", "wipeup", "wipedown"}
    panel.search.setText("")
    panel.rail.setCurrentRow(1)  # first category
    app.processEvents()
    assert panel.visible_presets()
    assert all(p.category == panel.visible_presets()[0].category
               for p in panel.visible_presets())
    thumb = preset_thumbnail(lib.TRANSITION_PRESETS[1])
    assert not thumb.isNull() and thumb.width() == 240
    panel.close()

    view = TimelineEditorView(project_path=str(tmp_path / "p.json"),
                              theme="dark", embedded=True)
    try:
        view.resize(1400, 850)
        view.show()
        app.processEvents()
        assert set(view.library_panels) == {
            "transition", "title", "caption", "effect", "audio"}
        tab_labels = [view.left_tabs.tabText(i)
                      for i in range(view.left_tabs.count())]
        assert tab_labels[:6] == ["Media", "Transitions", "Titles",
                                  "Captions", "Effects", "Audio"]
        view.timeline = _timeline()
        view.canvas.set_timeline(view.timeline)
        view.canvas.playhead = 1.0

        # Click-apply title at playhead.
        view.apply_library_preset(lib.find_preset("title:hook"))
        titles = [c for c in view.timeline.clips
                  if c.effects.get("library_preset") == "title:hook"]
        assert len(titles) == 1 and titles[0].start == 1.0

        # Drag-drop payload: transition onto the 8s boundary.
        view.on_library_dropped(
            json.dumps({"kind": "transition",
                        "id": "transition:flash", "duration": 0.3}),
            8.0, 0)
        scene3 = lib.base_clips(view.timeline)[2]
        assert scene3.transition_style == "flash"
        assert scene3.transition == 0.3

        # Caption style + effect apply.
        view.apply_library_preset(lib.find_preset("caption:boxed"))
        assert view.project.settings["caption_style"]["preset"] == (
            "caption:boxed")
        view.selected_id = lib.base_clips(view.timeline)[0].id
        view.apply_library_preset(lib.find_preset("effect:vignette"))
        assert lib.base_clips(view.timeline)[0].effects["vignette"] == 0.7

        # Media grid/list toggle.
        view.media_bin.add_media(os.path.abspath(__file__))
        view._set_media_view_mode("list")
        assert view.media_bin.view_mode == "list"
        view._set_media_view_mode("grid")
        assert view.media_bin.view_mode == "grid"
    finally:
        view.close()
