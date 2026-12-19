"""Tests for the StoryCore foundation."""
from pathlib import Path
import shutil
import subprocess

import pytest
from core.storycore.director import compile_recap, plan_visuals
from core.storycore.memory import StoryMemory, segment_scenes
from core.storycore.schema import (
    NarrationLine, RecapPlan, ShotRecord, VisualChoice,
)


def _synthetic_video(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg is required for StoryCore ingest tests")
    path = tmp_path / "episode.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        "color=c=red:s=320x240:r=10:d=1", "-f", "lavfi", "-i",
        "color=c=blue:s=320x240:r=10:d=1", "-filter_complex",
        "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True, text=True)
    return str(path)


def _shots():
    return [
        ShotRecord("s1", "ep1.mp4", 0, 4, "hero stands",
                   ["hero"], "calm", "city", quality=0.9),
        ShotRecord("s2", "ep1.mp4", 4, 9, "guard attacks",
                   ["hero", "guard"], "tension", "city", quality=0.8),
        ShotRecord("s3", "ep1.mp4", 10, 15, "hero draws sword",
                   ["hero"], "determination", "city", quality=0.95),
    ]


def test_schema_roundtrip():
    plan = RecapPlan(
        [NarrationLine("l1", "The hero waits.", 3.0, characters=["hero"])],
        [VisualChoice("l1", "s1", 0, 3)])
    data = plan.to_dict()
    assert RecapPlan.from_dict(data).lines[0].text == "The hero waits."
    shot = ShotRecord.from_dict(_shots()[0].to_dict())
    assert shot.characters == ["hero"]


def test_scene_segmentation():
    scenes = segment_scenes(_shots(), gap_threshold=1.0)
    assert len(scenes) == 2 or len(scenes) == 1
    assert scenes[0].shot_ids


def test_visual_plan_and_compile():
    memory = StoryMemory(_shots())
    lines = [
        NarrationLine("l1", "The hero waits.", 3.0, characters=["hero"]),
        NarrationLine("l2", "The guard attacks.", 4.0,
                      characters=["guard"], emotion="tension"),
    ]
    plan = plan_visuals(lines, memory)
    assert len(plan.choices) == 2
    assert plan.choices[0].shot_id != plan.choices[1].shot_id
    timeline = compile_recap(plan, memory)
    assert len(timeline.clips) >= 4
    assert timeline.duration > 5


def test_episode_ingest_is_cached(tmp_path, monkeypatch):
    from core.storycore import ingest as module
    module.CACHE = tmp_path / "cache"
    video = _synthetic_video(tmp_path)
    report = module.ingest_episode(video, use_cache=True)
    assert report.shots >= 1
    assert Path(report.cache_path).is_file()
    second = module.ingest_episode(video, use_cache=True)
    assert second.cache_path == report.cache_path


def test_pipeline_builds_recap(tmp_path, monkeypatch):
    from core.storycore import ingest as ingest_module
    from core.storycore.pipeline import build_recap
    ingest_module.CACHE = tmp_path / "cache"
    result = build_recap(_synthetic_video(tmp_path), target_seconds=10,
                         out_dir=str(tmp_path / "out"), use_cache=True, voice=False)
    assert result.timeline.clips
    assert result.plan.lines
    assert Path(result.report_path).is_file()


def test_transcript_assignment():
    from core.storycore.perceive import assign_transcript
    shots = _shots()
    words = [{"start": 4.2, "end": 5.0, "text": "Run!"},
             {"start": 10.2, "end": 11.0, "text": "The sword."}]
    rows = assign_transcript(shots, words)
    assert rows[1].action == "Run!"
    assert rows[2].action == "The sword."


def test_llm_script_director_with_mock():
    from core.storycore.script import write_script
    memory = StoryMemory(_shots())
    memory.scenes = []
    from core.storycore.memory import segment_scenes
    memory.scenes = segment_scenes(memory.shots)
    import json
    class Fake:
        def generate_text(self, prompt, system_prompt=None):
            return json.dumps({"lines": [{
                "id": "l1", "text": "The hero waits.",
                "target_seconds": 3, "characters": ["hero"],
                "intent": "setup"}]})
    lines = write_script(memory, 10, provider=Fake())
    assert lines[0].text == "The hero waits."
    assert lines[0].characters == ["hero"]


def test_cast_inference_and_mix_policy():
    from core.storycore.cast import infer_cast
    from core.storycore.audio import mix_policy
    memory = StoryMemory(_shots())
    from core.storycore.memory import segment_scenes
    memory.scenes = segment_scenes(memory.shots)
    class Fake:
        def generate_text(self, prompt, system_prompt=None):
            return '{"names":["Hero"]}'
    bank = infer_cast(memory, provider=Fake())
    assert bank[0].name == "Hero"
    assert mix_policy().dialogue_db == -60.0


def test_visual_attachment_and_unique_refs():
    from core.storycore.vision import attach_visuals
    from core.storycore.script import _ensure_unique_shots
    from core.storycore.schema import NarrationLine
    memory = StoryMemory(_shots())
    from core.storycore.memory import segment_scenes
    memory.scenes = segment_scenes(memory.shots)
    rows = [{"shot_id": "s1", "description": "hero waits"},
            {"shot_id": "s2", "description": "guard attacks"}]
    assert attach_visuals(memory, rows) == 2
    assert memory.shots[0].visual == "hero waits"
    lines = [NarrationLine("a", "one", 2, shot_id="s1"),
             NarrationLine("b", "two", 2, shot_id="s1")]
    _ensure_unique_shots(lines, memory)
    assert lines[0].shot_id != lines[1].shot_id


def test_visual_shot_selection():
    from core.storycore.visual_index import select_visual_shots
    memory = StoryMemory(_shots())
    from core.storycore.memory import segment_scenes
    memory.scenes = segment_scenes(memory.shots)
    picks = select_visual_shots(memory, count=2)
    assert picks and len(picks) <= 2
    assert len({shot.id for shot in picks}) == len(picks)


def test_feedback_ranker(tmp_path):
    from core.storycore.feedback import FeedbackStore
    store = FeedbackStore(str(tmp_path / "feedback.jsonl"))
    store.record("l1", "s3", 1)
    store.record("l1", "s1", -1)
    assert store.bias()["s3"] == 1.0
    shots = _shots()
    assert store.rank(shots)[0].id == "s3"


def test_named_face_identity_matching():
    from core.storycore.identity import FaceSample, assign_names
    from core.storycore.schema import CharacterRecord
    cast = [CharacterRecord("c1", "Hero", appearance=[1.0, 0.0]),
            CharacterRecord("c2", "Villain", appearance=[0.0, 1.0])]
    names = assign_names([FaceSample("s1", [0.95, 0.05])], cast)
    assert names["s1"] == "Hero"


def test_evaluation_report(tmp_path):
    from core.storycore.evaluate import write_evaluation
    memory = StoryMemory(_shots())
    from core.storycore.memory import segment_scenes
    memory.scenes = segment_scenes(memory.shots)
    from core.storycore.schema import NarrationLine
    from core.storycore.director import plan_visuals
    memory.shots[0].visual = "hero waits"
    lines = [NarrationLine("l1", "The hero waits.", 2, shot_id="s1")]
    plan = plan_visuals(lines, memory)
    report = write_evaluation(str(tmp_path / "eval.json"), plan, memory, 10)
    assert report["coverage"] >= 0
    assert report["human_rubric"]


def test_narration_quality_gate():
    from core.storycore.factuality import check_line
    assert "too_short" in check_line("Short.", "evidence")
    assert any(i.startswith("meta:") for i in check_line(
        "The timeline jumps ahead and there is no summary here.", "x"))


def test_caption_chunks_are_readable():
    from core.storycore.continuous import caption_chunks
    text = ("This is a long narration sentence that must be split. "
            "It contains several clauses and details for the viewer. "
            "The caption should not cover the whole screen.")
    chunks = caption_chunks(text, 90)
    assert len(chunks) >= 2
    assert all(len(chunk) <= 90 for chunk in chunks)
