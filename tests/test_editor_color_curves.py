"""Color curves + preview/export grade fidelity."""
import shutil
import subprocess

import pytest

pytest.importorskip("numpy")
pytest.importorskip("PIL")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from core.editor.color_curves import (  # noqa: E402
    apply_curves_array, curves_filter, normalize_curves, set_curve_preset)
from core.editor.model import Timeline, TimelineClip  # noqa: E402
from core.editor.preview_grade import (  # noqa: E402
    apply_preview_grade, grade_is_identity)
from core.render.long_video import _effect_filters  # noqa: E402
from core.project import Segment  # noqa: E402


def test_normalize_and_filter():
    assert normalize_curves({"master": [[0, 0], [1, 1]]}) == {}
    assert normalize_curves("junk") == {}
    curves = normalize_curves(
        {"master": [[1, 1], [0.5, 0.7], [0, 0], [0.5, 0.6]],
         "r": [[0, 0.1], [1, 1]]})
    assert curves["master"] == [[0.0, 0.0], [0.5, 0.6], [1.0, 1.0]]
    text = curves_filter(curves)
    assert text.startswith("curves=master='0.000/0.000 0.500/0.600")
    assert "r='0.000/0.100 1.000/1.000'" in text
    assert curves_filter(None) == ""


def test_curves_reach_export_filter_and_preset():
    clip = TimelineClip("a.mp4", 0, 2)
    set_curve_preset(clip, "s_curve")
    assert clip.effects["color_curves"]["master"][1] == [0.25, 0.18]
    chain = _effect_filters(
        Segment(id=1, analysis_data={"effects": clip.effects}), 2.0)
    assert "curves=master=" in chain
    set_curve_preset(clip, "identity")
    assert "color_curves" not in clip.effects
    # color_enabled=0 bypasses curves like the rest of the grade.
    set_curve_preset(clip, "s_curve")
    clip.effects["color_enabled"] = 0.0
    chain = _effect_filters(
        Segment(id=1, analysis_data={"effects": clip.effects}), 2.0)
    assert "curves=" not in chain


def test_preview_grade_covers_gamma_hue_curves():
    array = np.full((4, 4, 3), 0.25, dtype=np.float32)
    array[:, :, 0] = 0.8
    assert grade_is_identity({})
    assert not grade_is_identity({"gamma": 1.4})
    graded = apply_preview_grade(array, {"gamma": 2.0})
    assert graded.mean() > array.mean()  # gamma>1 brightens mids
    shifted = apply_preview_grade(array, {"hue": 120})
    assert shifted[0, 0, 1] > shifted[0, 0, 0]  # red -> green
    curved = apply_curves_array(
        np.full((2, 2, 3), 0.5, dtype=np.float32),
        {"master": [[0, 0], [0.5, 0.75], [1, 1]]})
    assert abs(float(curved[0, 0, 0]) - 0.75) < 1e-6


def test_preview_matches_export(tmp_path):
    """Preview grade vs real ffmpeg export frame: mean abs diff.

    Tolerance 0.06 (of 1.0) covers codec + colorspace conversion;
    a missing grade component (curves/gamma/hue) blows past it.
    """
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    from core.editor.render import render_timeline
    # Color gradient source so every channel/tonal band is exercised.
    width, height = 128, 96
    xs = np.linspace(0, 1, width, dtype=np.float32)
    ys = np.linspace(0, 1, height, dtype=np.float32)
    source_array = np.stack([
        np.tile(xs, (height, 1)),
        np.tile(ys[:, None], (1, width)),
        np.full((height, width), 0.4, dtype=np.float32)], axis=2)
    source = tmp_path / "gradient.png"
    Image.fromarray(
        (source_array * 255).astype(np.uint8)).save(source)
    effects = {
        "brightness": 0.03, "contrast": 1.1, "saturation": 1.2,
        "gamma": 1.15, "temperature": 0.3, "hue": 15,
        "color_curves": {"master": [[0, 0.02], [0.5, 0.58], [1, 0.98]]},
        "color_enabled": 1.0,
    }
    timeline = Timeline()
    timeline.add(TimelineClip(
        str(source), 0, 1.0, media_type="image", effects=dict(effects)))
    output = tmp_path / "export.mp4"
    render_timeline(timeline, str(output), {
        "width": width, "height": height, "fps": 10,
        "quality_preset": "Draft"})
    frame = tmp_path / "frame.png"
    result = subprocess.run(
        [shutil.which("ffmpeg"), "-ss", "0.5", "-i", str(output),
         "-frames:v", "1", "-y", str(frame)],
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr[-500:]
    exported = np.asarray(
        Image.open(frame).convert("RGB"), dtype=np.float32) / 255.0
    preview = apply_preview_grade(source_array, effects)
    # Compare interiors (edges may carry scaling/padding differences).
    diff = np.abs(exported[8:-8, 8:-8] - preview[8:-8, 8:-8]).mean()
    assert diff < 0.06, f"preview/export mean abs diff {diff:.4f}"
