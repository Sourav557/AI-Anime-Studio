"""Audio/SFX/export tools not covered by the general pro-tools test."""
import wave

from core.agent.tools import apply_patch
from core.editor.model import Timeline, TimelineClip


def test_sfx_silence_and_export_tools(tmp_path):
    voice = tmp_path / "voice.wav"
    with wave.open(str(voice), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * 32000)
    timeline = Timeline()
    audio = TimelineClip(source_path=str(voice), start=0, duration=2,
                         track=2, media_type="audio", role="audio")
    timeline.add(audio)
    result = apply_patch(timeline, [
        {"tool": "auto_sfx", "args": {
            "folder": "samples/audio", "times": [0.5], "volume": 0.3}},
        {"tool": "mute_silences", "args": {"clip_id": audio.id}},
        {"tool": "export_decision", "args": {
            "width": 1080, "height": 1920, "fps": 30}},
    ])
    assert result.ok, result.errors
    assert any(clip.name == "SFX" for clip in result.timeline.clips)
    muted = next(clip for clip in result.timeline.clips
                 if clip.id == audio.id)
    assert muted.volume_keyframes
    assert result.timeline.markers[0]["kind"] == "export"
