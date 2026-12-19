"""Caption grouping and timing for word-level transcripts."""
from core.editor.model import Timeline, caption_groups
from core.project import Dialogue, Project, Segment, Visual


def test_caption_groups_merge_short_words():
    words = [
        Dialogue(start=1.0 + index * 0.2, end=1.2 + index * 0.2,
                 text=word)
        for index, word in enumerate(
            "Shocking proof exposes a hidden trader".split())
    ]
    groups = caption_groups(words, visual_start=1.0, duration=6.0)
    assert len(groups) == 1
    assert groups[0][2] == "Shocking proof exposes a hidden trader"


def test_caption_mode_off_and_safe_area():
    project = Project(name="Modes")
    project.settings["caption_mode"] = "off"
    segment = Segment(
        id=1, visual=Visual(type="clip", file="samples/test.mp4",
                            start=0.0, end=4.0))
    segment.dialogue = [Dialogue(start=0.2, end=1.0, text="Hello")]
    project.segments = [segment]
    assert not [c for c in Timeline.from_project(project).clips
                if c.role == "caption"]
    project.settings["caption_mode"] = "safe_area"
    caption = next(c for c in Timeline.from_project(project).clips
                   if c.role == "caption")
    assert caption.effects.get("caption_safe_area") is True


def test_caption_side_is_chosen_per_caption(monkeypatch, tmp_path):
    import core.editor.source_text as source_text
    project = Project(name="PerCaption")
    project.settings["caption_avoid_source"] = True
    source = tmp_path / "source.mp4"
    source.write_bytes(b"placeholder")
    segment = Segment(
        id=1, visual=Visual(type="clip", file=str(source),
                            start=0.0, end=8.0))
    segment.dialogue = [
        Dialogue(start=0.2, end=0.9, text="First line"),
        Dialogue(start=5.0, end=5.8, text="Second line"),
    ]
    project.segments = [segment]
    monkeypatch.setattr(
        source_text, "caption_side",
        lambda _path, seconds: "top" if seconds < 2 else "bottom")
    captions = [clip for clip in Timeline.from_project(project).clips
                if clip.role == "caption"]
    assert len(captions) == 2
    assert captions[0].effects.get("caption_safe_area") is True
    assert not captions[1].effects.get("caption_safe_area")


def test_auto_caption_mode_uses_detection(monkeypatch):
    import core.editor.project_sync as sync
    project = Project(name="Auto")
    project.settings["caption_mode"] = "auto"
    project.segments = [Segment(
        id=1, visual=Visual(type="clip", file="samples/test.mp4",
                            start=0.0, end=4.0))]
    monkeypatch.setattr(
        sync, "detect_project_captions",
        lambda _project: {"has_source_captions": True, "confidence": 0.8})
    sync.ensure_timeline(project)
    assert project.settings["caption_mode"] == "safe_area"
    assert project.settings["source_caption_detection"]["confidence"] == 0.8


def test_from_project_groups_word_dialogues_and_rebases_time():
    project = Project(name="Captions")
    segment = Segment(
        id=1, visual=Visual(type="clip", file="samples/test.mp4",
                            start=2.0, end=8.0))
    segment.dialogue = [
        Dialogue(start=2.5, end=2.9, text="One"),
        Dialogue(start=3.0, end=3.4, text="two"),
        Dialogue(start=3.5, end=3.9, text="three"),
    ]
    project.segments = [segment]
    timeline = Timeline.from_project(project)
    captions = [clip for clip in timeline.clips if clip.role == "caption"]
    assert len(captions) == 1
    assert captions[0].start == 0.5
    assert captions[0].text == "One two three"
