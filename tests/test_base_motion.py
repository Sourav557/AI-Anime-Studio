from PIL import Image

from core.editor.model import Timeline, TimelineClip
from core.editor.render import render_timeline


def test_base_clip_ken_burns_renders(tmp_path):
    image = tmp_path / "panel.png"
    Image.new("RGB", (400, 700), (30, 90, 140)).save(image)
    timeline = Timeline()
    clip = TimelineClip(
        source_path=str(image), start=0, duration=2, track=0,
        media_type="image", role="video")
    clip.scale_keyframes = [
        {"time": 0, "value": 1.0},
        {"time": 2, "value": 1.05},
    ]
    clip.position_keyframes = [
        {"time": 0, "x": -8, "y": 0},
        {"time": 2, "x": 8, "y": 3},
    ]
    clip.rotation_keyframes = [
        {"time": 0, "value": -0.2},
        {"time": 2, "value": 0.2},
    ]
    timeline.add(clip)
    output = tmp_path / "motion.mp4"
    render_timeline(timeline, str(output), {
        "width": 320, "height": 568, "fps": 25,
        "frame_fill": "blur", "crf": 28})
    assert output.exists() and output.stat().st_size > 1024
