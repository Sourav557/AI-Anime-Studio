"""Keyframe graph editor tests."""
from PySide6.QtWidgets import QApplication

from core.editor.model import TimelineClip
from ui.components.timeline_editor import CurveEditorDialog


def test_position_curves_merge_x_and_y():
    app = QApplication.instance() or QApplication([])
    clip = TimelineClip(
        "clip.mp4", start=0, duration=4, track=1,
        position_keyframes=[
            {"time": 1.0, "x": 10.0, "y": 20.0},
            {"time": 2.0, "x": 30.0, "y": 40.0},
        ])
    dialog = CurveEditorDialog(clip)
    dialog.combo.setCurrentText("Position X")
    assert dialog.canvas.points[0]["value"] == 10.0
    dialog.canvas.points[0]["value"] = 99.0
    dialog.combo.setCurrentText("Position Y")
    dialog.canvas.points[1]["value"] = 77.0
    attr, points = dialog.values()
    assert attr == "position_keyframes"
    assert points[0]["x"] == 99.0
    assert points[1]["y"] == 77.0
    dialog.close()
    app.processEvents()
