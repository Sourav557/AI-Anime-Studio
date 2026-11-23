"""Tests for the agent post-edit quality gate."""
from core.agent.quality import normalize_timeline
from core.editor.model import Timeline, TimelineClip
from core.project import Dialogue, Project, Segment, Visual


def test_source_captions_collisions_and_grade_are_fixed():
    project = Project(name="gate", source_type="comic", source_files=[])
    segment = Segment(
        id=1, visual=Visual(type="image", file="x.jpg", start=0, end=5),
        narration="Ji-u faces the crowd.",
        dialogue=[Dialogue(start=0, end=1, text="CHATTER")])
    project.add_segment(segment)
    timeline = Timeline()
    timeline.add(TimelineClip(
        source_path="", start=0, duration=2, track=3, role="caption",
        media_type="caption", text="CHATTER"))
    timeline.add(TimelineClip(
        source_path="", start=1.2, duration=2, track=3, role="caption",
        media_type="caption", text="Ji-u faces the crowd."))
    timeline.add(TimelineClip(
        source_path="a.png", start=0, duration=4, track=0,
        media_type="image", role="video",
        effects={"brightness": 0.8, "contrast": 2.0}))
    notes = normalize_timeline(timeline, project)
    assert notes
    assert not any(clip.text == "CHATTER" for clip in timeline.clips)
    captions = sorted(
        (clip for clip in timeline.clips if clip.role == "caption"),
        key=lambda clip: clip.start)
    assert len(captions) == 1
    assert captions[0].end <= 1.2 or captions[0].start >= 1.2
    video = next(clip for clip in timeline.clips if clip.role == "video")
    assert video.effects["brightness"] <= 0.12
    assert video.effects["contrast"] <= 1.2
