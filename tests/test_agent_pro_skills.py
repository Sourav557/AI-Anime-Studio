"""Tests for the expanded professional agent tool set."""
import wave

from core.agent.tools import apply_patch
from core.editor.model import Timeline, TimelineClip


def _wav(path):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * 1600)
    return str(path)


def test_professional_tools_apply(tmp_path):
    image = tmp_path / "broll.png"
    image.write_bytes(b"not-an-image")  # path existence is what the tool needs
    music = _wav(tmp_path / "music.wav")
    timeline = Timeline()
    video = TimelineClip(
        source_path="a.png", start=0, duration=4, track=0,
        media_type="image", role="video", angles=["cam_a", "cam_b"])
    audio = TimelineClip(
        source_path="a.wav", start=0, duration=3, track=2,
        media_type="audio", role="audio")
    timeline.add(video)
    timeline.add(audio)
    steps = [
        {"tool": "set_jl_cut", "args": {"clip_id": audio.id, "offset": 0.12}},
        {"tool": "insert_broll", "args": {
            "path": str(image), "start": 1.0, "duration": 0.8}},
        {"tool": "reframe_subject", "args": {
            "clip_id": video.id, "x": 12, "y": -8, "scale": 1.2}},
        {"tool": "beat_sync", "args": {"bpm": 120}},
        {"tool": "trim_silence", "args": {
            "clip_id": audio.id, "lead": 0.1, "tail": 0.2}},
        {"tool": "select_music", "args": {"path": music, "volume": 0.1}},
        {"tool": "set_color_grade", "args": {
            "clip_id": video.id, "contrast": 1.1, "saturation": 1.2}},
        {"tool": "set_keyframes", "args": {
            "clip_id": video.id, "property": "scale",
            "points": [{"time": 0, "value": 1.0},
                       {"time": 1, "value": 1.1}]}},
        {"tool": "multicam_cut", "args": {
            "clip_id": video.id, "at": 1.0, "angle_index": 1}},
    ]
    result = apply_patch(timeline, steps)
    assert result.ok, result.errors
    assert len(result.changes) == len(steps)
    clips = result.timeline.clips
    assert any(clip.role == "audio" and clip.audio_bus == "music" for clip in clips)
    assert any(clip.name == "B-roll" for clip in clips)
    assert any(clip.angle_index == 1 for clip in clips)
    assert any(clip.scale_keyframes for clip in clips)
