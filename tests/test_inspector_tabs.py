"""M2 inspector tabs: Video / Color / Speed / Audio.

Covers param storage round-trip, render filter strings, speed preset
segments, keyframe toggle store/remove, animation baking, and GUI
tab switching + slider edits changing the model.
"""
import pytest

from core.editor.inspector import (
    SPEED_RAMP_PRESETS, apply_animation, apply_grade, apply_speed_preset,
    apply_uniform_speed, atempo_chain, audio_chain_filters,
    audio_segment_filters, segment_output_factor, segments_valid,
    source_span, toggle_keyframe,
)
from core.editor.model import TimelineClip
from core.project import Segment
from core.render.long_video import _effect_filters


def video_clip(**kwargs):
    return TimelineClip("clip.mp4", start=0.0, duration=4.0, **kwargs)


def audio_clip(**kwargs):
    return TimelineClip("voice.wav", start=0.0, duration=4.0, track=2,
                        media_type="audio", role="audio", **kwargs)


# -- storage round-trip ---------------------------------------------------

def test_inspector_params_round_trip():
    clip = video_clip()
    clip.inspector = {"fit_mode": "fill", "transform_enabled": False,
                      "animation_preset": "ken_burns"}
    clip.effects = {"saturation": 1.4, "temperature": 0.5,
                    "vignette": 0.4, "color_enabled": 1.0}
    clip.audio_fade_in = 0.5
    clip.audio_fade_out = 1.25
    clip.pan = -0.4
    clip.denoise = True
    clip.normalize_audio = True
    apply_speed_preset(clip, "hero-moment")
    restored = TimelineClip.from_dict(clip.to_dict())
    assert restored.inspector == clip.inspector
    assert restored.effects == clip.effects
    assert restored.speed_segments == clip.speed_segments
    assert restored.audio_fade_in == 0.5
    assert restored.audio_fade_out == 1.25
    assert restored.pan == -0.4
    assert restored.denoise is True
    assert restored.normalize_audio is True
    assert restored.duration == pytest.approx(clip.duration)
    assert restored.source_duration == pytest.approx(4.0)


def test_speed_floor_is_tenth():
    clip = video_clip()
    apply_uniform_speed(clip, 0.05)
    assert clip.speed == 0.1
    assert clip.duration == pytest.approx(40.0)
    restored = TimelineClip.from_dict(clip.to_dict())
    assert restored.speed == 0.1


# -- color render filters ---------------------------------------------------

def test_color_filters_render_honored():
    effects = {"brightness": 0.1, "contrast": 1.2, "saturation": 1.3,
               "temperature": 0.5, "tint": -0.4, "exposure": 0.3,
               "highlights": -0.5, "shadows": 0.4, "vibrance": 0.3,
               "hue": 20.0, "hsl_saturation": 1.2, "vignette": 0.5}
    filters = _effect_filters(
        Segment(id=1, analysis_data={"effects": effects}), 4.0, 640, 360)
    assert "exposure=exposure=0.300" in filters
    assert "eq=brightness=0.100:contrast=1.200:saturation=1.300" in filters
    assert "colorbalance=" in filters
    assert "hue=h=20.00:s=1.200" in filters
    assert "vibrance=intensity=0.300" in filters
    assert "vignette=angle=" in filters


def test_color_section_toggle_bypasses_grade():
    effects = {"saturation": 1.5, "temperature": 0.8,
               "color_enabled": 0.0, "fade_in": 0.5}
    filters = _effect_filters(
        Segment(id=1, analysis_data={"effects": effects}), 4.0, 640, 360)
    assert "eq=" not in filters
    assert "colorbalance" not in filters
    assert "fade=t=in" in filters  # motion/fade effects still apply


def test_grade_presets_reuse_library_grades():
    clip = video_clip()
    apply_grade(clip, "warm")
    assert clip.effects["temperature"] == 0.8
    assert clip.effects["saturation"] == 1.1
    assert clip.inspector["color_preset"] == "warm"
    apply_grade(clip, "none")
    assert clip.effects["temperature"] == 0.0
    assert clip.effects["saturation"] == 1.0


# -- speed ------------------------------------------------------------------

def test_uniform_speed_preserves_source_span():
    clip = video_clip()
    apply_uniform_speed(clip, 2.0)
    assert clip.duration == pytest.approx(2.0)
    assert source_span(clip) == pytest.approx(4.0)
    apply_uniform_speed(clip, 0.5)
    assert clip.duration == pytest.approx(8.0)
    assert clip.speed_segments == []


def test_speed_ramp_presets_valid_and_duration_math():
    for preset_id, _name, _raw in SPEED_RAMP_PRESETS:
        clip = video_clip()
        assert apply_speed_preset(clip, preset_id)
        assert segments_valid(clip.speed_segments)
        expected = 4.0 * segment_output_factor(clip.speed_segments)
        assert clip.duration == pytest.approx(expected)
        assert source_span(clip) == pytest.approx(4.0)
    # Bullet Time: 1.4/1.6 + 1.2/0.25 + 1.4/1.6 = 6.55s from 4s source.
    clip = video_clip()
    apply_speed_preset(clip, "bullet-time")
    assert clip.duration == pytest.approx(6.55)


def test_segments_valid_rejects_gaps():
    assert not segments_valid([])
    assert not segments_valid(
        [{"start": 0.0, "end": 0.5, "speed": 1.0}])
    assert not segments_valid(
        [{"start": 0.0, "end": 0.6, "speed": 1.0},
         {"start": 0.5, "end": 1.0, "speed": 1.0}])
    assert not segments_valid(
        [{"start": 0.0, "end": 1.0, "speed": 9.0}])


def test_atempo_chain_range():
    assert atempo_chain(1.0) == []
    assert atempo_chain(0.25) == ["atempo=0.5000", "atempo=0.5000"]
    assert atempo_chain(4.0) == ["atempo=2.0000", "atempo=2.0000"]
    assert atempo_chain(1.5) == ["atempo=1.5000"]


# -- audio render filters -----------------------------------------------------

def test_audio_chain_filters():
    clip = audio_clip(volume=0.8, audio_fade_in=0.5, audio_fade_out=1.0,
                      pan=0.5, denoise=True, normalize_audio=True)
    apply_uniform_speed(clip, 2.0)
    chain = ",".join(audio_chain_filters(clip, clip.duration))
    assert "atempo=2.0000" in chain
    assert "afftdn=nf=-25" in chain
    assert "dynaudnorm" in chain
    assert "afade=t=in:st=0:d=0.500" in chain
    assert "afade=t=out:st=1.000:d=1.000" in chain
    assert "pan=stereo|c0=0.500*c0|c1=1.000*c1" in chain


def test_audio_segment_graph():
    clip = audio_clip()
    apply_speed_preset(clip, "montage")
    graph = ";".join(audio_segment_filters(clip, "1:a", "aseg", "a1"))
    assert "asplit=4" in graph
    assert "atrim=start=0.000:end=1.000" in graph
    assert "atempo=" in graph
    assert "concat=n=4:v=0:a=1[aseg]" in graph


# -- keyframes + animation ----------------------------------------------------

def test_keyframe_toggle_store_remove():
    clip = video_clip(opacity=0.8)
    assert toggle_keyframe(clip, "opacity", 1.5) is True
    assert clip.opacity_keyframes == [{"time": 1.5, "value": 0.8}]
    assert toggle_keyframe(clip, "opacity", 1.52) is False
    assert clip.opacity_keyframes == []
    assert toggle_keyframe(clip, "position", 2.0) is True
    assert clip.position_keyframes[0]["x"] == clip.position_x
    restored = TimelineClip.from_dict(clip.to_dict())
    assert restored.position_keyframes == clip.position_keyframes


def test_animation_presets_bake_keyframes():
    clip = video_clip()
    apply_animation(clip, "fade_in_out", duration=0.5)
    assert [k["value"] for k in clip.opacity_keyframes] == \
        [0.0, 1.0, 1.0, 0.0]
    apply_animation(clip, "ken_burns", direction="right")
    assert clip.scale_keyframes[0]["value"] < \
        clip.scale_keyframes[-1]["value"]
    assert clip.position_keyframes[-1]["x"] > 0
    apply_animation(clip, "slide_in", direction="left", duration=0.6)
    assert clip.position_keyframes[0]["x"] < 0
    assert clip.scale_keyframes  # routes base render through zoompan
    apply_animation(clip, "none")
    assert clip.opacity_keyframes == []
    assert clip.scale_keyframes == []


# -- GUI ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_gui_tabs_and_slider_changes_model(qapp):
    from ui.components.inspector_panel import InspectorTabs
    tabs = InspectorTabs()
    assert [tabs.tabText(i) for i in range(4)] == \
        ["Video", "Color", "Speed", "Audio"]
    clip = video_clip()
    edits = []

    def on_edit(label, mutator):
        mutator(clip)
        edits.append(label)
        tabs.set_clip(clip)

    tabs.on_edit = on_edit
    tabs.set_clip(clip)
    tabs.show()
    qapp.processEvents()
    assert tabs.currentIndex() == 0
    assert tabs.isTabEnabled(3) is False  # video-only: no Audio tab
    tabs.setCurrentIndex(1)
    tabs.rows["color_saturation"].slider.setValue(150)
    assert clip.effects["saturation"] == pytest.approx(1.5)
    tabs.setCurrentIndex(2)
    tabs.rows["speed"].slider.setValue(200)
    assert clip.speed == pytest.approx(2.0)
    assert clip.duration == pytest.approx(2.0)
    # Keyframe diamond stores model units, toggles off again.
    tabs.setCurrentIndex(0)
    tabs.set_playhead(1.0)
    tabs.rows["opacity"].diamond.click()
    assert clip.opacity_keyframes == [{"time": 1.0, "value": 1.0}]
    tabs.rows["opacity"].diamond.click()
    assert clip.opacity_keyframes == []
    assert edits  # every change went through the host callback
    tabs.close()


def test_gui_audio_clip_tab_states(qapp):
    from ui.components.inspector_panel import InspectorTabs
    tabs = InspectorTabs()
    clip = audio_clip()
    tabs.on_edit = lambda label, mutator: (mutator(clip),
                                           tabs.set_clip(clip))
    tabs.set_clip(clip)
    tabs.show()
    qapp.processEvents()
    assert tabs.currentIndex() == 3
    assert [tabs.isTabEnabled(i) for i in range(4)] == \
        [False, False, True, True]
    tabs.rows["volume"].slider.setValue(60)
    assert clip.volume == pytest.approx(0.6)
    tabs.denoise_check.setChecked(True)
    assert clip.denoise is True
    tabs.close()


def test_gui_empty_state(qapp):
    from ui.components.inspector_panel import InspectorTabs
    tabs = InspectorTabs()
    tabs.set_clip(None)
    tabs.show()
    qapp.processEvents()
    assert tabs.empty_label.isVisible()
    assert not any(tabs.isTabEnabled(i) for i in range(4))
    tabs.close()
