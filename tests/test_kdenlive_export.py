"""Tests for the Kdenlive assembly handoff."""
import xml.etree.ElementTree as ET

from core.export.kdenlive import write_kdenlive_project
from core.project import Project, Segment, Visual, Audio


def test_kdenlive_project_contains_tracks_and_clips(tmp_path):
    visual = tmp_path / "panel.png"
    visual.write_bytes(b"fake image")
    audio = tmp_path / "narration.wav"
    audio.write_bytes(b"fake audio")
    project = Project(
        name="demo",
        settings={"width": 1080, "height": 1920, "fps": 30},
        segments=[Segment(
            id=1,
            visual=Visual(type="image", file=str(visual), start=0, end=4),
            audio=Audio(file=str(audio), duration=4),
        )],
    )
    output = tmp_path / "demo.kdenlive"
    write_kdenlive_project(project, str(output))
    assert output.exists()
    root = ET.parse(output).getroot()
    assert root.tag == "mlt"
    assert root.find("profile").get("width") == "1080"
    assert root.find("playlist[@id='playlist_video']") is not None
    assert root.find("playlist[@id='playlist_audio']") is not None
    resources = [p.text for p in root.findall(".//property[@name='resource']")]
    assert any("panel.png" in value for value in resources)
    assert any("narration.wav" in value for value in resources)
