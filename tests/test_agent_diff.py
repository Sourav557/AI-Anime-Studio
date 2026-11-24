from core.agent.diff import diff_timelines
from core.editor.model import Timeline, TimelineClip


def test_diff_reports_trim_and_added_clip():
    before = Timeline()
    clip = TimelineClip(source_path="a", start=0, duration=5, track=0,
                        media_type="image", role="video")
    before.add(clip)
    after = Timeline()
    changed = TimelineClip(source_path="a", start=0, duration=3, track=0,
                           media_type="image", role="video")
    changed.id = clip.id
    after.add(changed)
    after.add(TimelineClip(source_path="b", start=3, duration=2, track=0,
                           media_type="image", role="video"))
    rows = diff_timelines(before, after)
    assert any(row.field == "duration" for row in rows)
    assert any(row.kind == "added" for row in rows)
