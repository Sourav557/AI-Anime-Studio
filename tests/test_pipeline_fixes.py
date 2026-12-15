"""Regression tests for whole-pipeline honesty/sync fixes."""
import os

import pytest

from core.audio.voice_profile import normalize_voice_for_provider
from core.editor.commands import ApplyPlan
from core.editor.model import Timeline, TimelineClip, caption_groups
from core.editor.project_sync import ensure_timeline
from core.pipeline import runner
from core.project import Dialogue, Project, Segment, Visual
from core.subtitles import project_to_srt


def _seg(id=1, narration="Hello world this is narration", start=0.0, end=5.0,
         audio_duration=None, dialogue=None):
    seg = Segment(id=id, visual=Visual(type="clip", file="x.mp4",
                                       start=start, end=end),
                  narration=narration, dialogue=dialogue or [])
    if audio_duration:
        seg.audio.file = "a.wav"
        seg.audio.duration = audio_duration
    return seg


def test_mock_provider_refused_in_pipeline():
    project = Project(name="m")
    project.settings["llm"] = "mock"
    project.segments = [_seg()]
    with pytest.raises(ValueError, match="mock AI provider is for testing"):
        runner._provider(project)
    project.settings["allow_mock_provider"] = True
    assert runner._provider(project) is not None


def test_default_llm_is_local():
    assert Project().settings["llm"] == "ollama"


def test_srt_uses_timeline_cursor_not_source_time():
    project = Project(name="srt")
    # Hook-first reorder: source times 100s then 0s.
    project.segments = [_seg(1, "Hook line", 100.0, 105.0),
                        _seg(2, "Opening line", 0.0, 5.0)]
    srt = project_to_srt(project)
    assert "00:00:00,000 --> 00:00:05,000" in srt
    assert "00:00:05,000 --> 00:00:10,000" in srt
    assert "00:01:40" not in srt


def test_caption_groups_drop_out_of_range_dialogue():
    groups = caption_groups(
        [Dialogue(start=100.0, end=102.0, text="late")], 0.0, 5.0)
    assert groups == []


def test_narration_becomes_captions_without_dialogue(tmp_path):
    img = tmp_path / "panel.png"
    from PIL import Image
    Image.new("RGB", (400, 600), (200, 180, 160)).save(img)
    project = Project(name="comic")
    seg = Segment(id=1, visual=Visual(type="image", file=str(img),
                                      start=0.0, end=5.0),
                  narration="The hero finally returns home today")
    seg.audio.file = str(tmp_path / "a.wav")
    seg.audio.duration = 4.0
    (tmp_path / "a.wav").write_bytes(b"RIFF")
    project.segments = [seg]
    timeline = Timeline.from_project(project)
    captions = [c for c in timeline.clips if c.role == "caption"]
    assert captions and "hero" in " ".join(c.text for c in captions)


def test_ensure_timeline_preserves_user_title_clip(tmp_path):
    img = tmp_path / "panel.png"
    from PIL import Image
    Image.new("RGB", (400, 600), (200, 180, 160)).save(img)
    project = Project(name="keep")
    project.segments = [Segment(
        id=1, visual=Visual(type="image", file=str(img), start=0.0, end=5.0),
        narration="Narration here")]
    ensure_timeline(project)
    store = project.settings["sequences"]["seq1"]["timeline"]
    timeline = Timeline.from_dict(store)
    timeline.add(TimelineClip("", start=0.0, duration=2.0, track=4,
                              media_type="title", role="title",
                              name="My Title", text="Chapter 1"))
    project.settings["sequences"]["seq1"]["timeline"] = timeline.to_dict()
    ensure_timeline(project)  # next pipeline stage sync
    names = [c["name"] for c in
             project.settings["sequences"]["seq1"]["timeline"]["clips"]]
    assert "My Title" in names


def test_clip_id_survives_serialization():
    clip = TimelineClip("a.mp4", start=0.0, duration=2.0, name="Scene 1")
    restored = TimelineClip.from_dict(clip.to_dict())
    assert restored.id == clip.id
    from core.agent.diff import diff_timelines
    t1, t2 = Timeline(), Timeline()
    t1.add(clip)
    t2.add(restored)
    assert diff_timelines(t1, t2) == []


def test_apply_plan_empty_selection_is_noop():
    project = Project(name="p")
    project.segments = [_seg(1, "Original narration")]
    command = ApplyPlan(plan=object(), project=project, step_ids=[])
    command.execute(Timeline())  # must not raise / apply all
    assert project.segments[0].narration == "Original narration"


def test_voice_provider_normalization():
    assert normalize_voice_for_provider(
        "kokoro", "en-US-AvaMultilingualNeural") == "af_heart"
    assert normalize_voice_for_provider("kokoro", "af_heart") == "af_heart"
    assert "Neural" in normalize_voice_for_provider("edge", "af_heart")


def test_seo_parses_json_and_labels_fallback():
    from core.ai.seo import generate_seo_metadata

    class Good:
        def generate_text(self, prompt, system_prompt=None):
            return ('{"title": "He Returns!", "description": "Watch it", '
                    '"hashtags": ["anime", "#recap"]}')
    seo = generate_seo_metadata(Project(name="x"), Good())
    assert seo["title"] == "He Returns!"
    assert seo["hashtags"] == ["#anime", "#recap"]

    class Bad:
        def generate_text(self, prompt, system_prompt=None):
            raise RuntimeError("down")
    seo = generate_seo_metadata(Project(name="x"), Bad())
    assert seo.get("fallback") is True


def test_no_hardcoded_e_drive_paths():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    offenders = []
    for folder in ("core", "ui"):
        for dirpath, _, files in os.walk(os.path.join(root, folder)):
            for name in files:
                if name.endswith(".py"):
                    text = open(os.path.join(dirpath, name),
                                encoding="utf-8", errors="ignore").read()
                    if "E:/Anime AI Studio Data" in text:
                        offenders.append(os.path.join(dirpath, name))
    assert offenders == []
