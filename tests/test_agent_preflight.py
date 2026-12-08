"""Preflight relinks media, drops unrecoverable clips, repairs captions."""
from core.agent.preflight import preflight_timeline
from core.editor.model import Timeline, TimelineClip
from core.project import Project


def test_preflight_relinks_by_basename(tmp_path):
    actual = tmp_path / "panel.jpg"
    actual.write_bytes(b"x")
    timeline = Timeline()
    clip = TimelineClip("Z:/old/panel.jpg", 0, 3)
    timeline.add(clip)
    project = Project(name="preflight", source_files=[str(actual)])
    fixed, report = preflight_timeline(timeline, str(tmp_path / "p.json"), project)
    assert report.relinked == 1
    assert fixed.clips[0].source_path == str(actual)


def test_preflight_drops_unrecoverable_media(tmp_path):
    timeline = Timeline()
    timeline.add(TimelineClip("Z:/gone.mp4", 0, 3, track=0, role="video"))
    timeline.add(TimelineClip("", 0, 1, track=3, role="caption",
                              media_type="caption", text="caption"))
    project = Project(name="preflight")
    fixed, report = preflight_timeline(timeline, str(tmp_path / "p.json"), project)
    assert report.removed
    assert not any(clip.role == "video" for clip in fixed.clips)
    assert any(clip.role == "caption" for clip in fixed.clips)


def test_preflight_repairs_caption_collisions(tmp_path):
    timeline = Timeline()
    for text in ("a", "b", "c"):
        clip = TimelineClip("", 0, 2, track=3, role="caption",
                            media_type="caption", text=text)
        clip.start = 1.0
        timeline.add(clip)
    project = Project(name="preflight")
    fixed, report = preflight_timeline(timeline, str(tmp_path / "p.json"), project)
    assert report.caption_fixes >= 1
    captions = [clip for clip in fixed.clips if clip.role == "caption"]
    assert len(captions) == 1
