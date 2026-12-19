"""Tests for the episode explainer engine (core/explainer)."""
import json
import shutil
import subprocess

import pytest

from core.explainer.analysis import (ExplainerError, analyze_video,
                                     boundaries_from_diffs, dedupe_keyframes,
                                     group_words, probe_media)
from core.explainer.render import build_ass
from core.explainer.script import (generate_narration, plan_segments,
                                    refit_segments, select_beats,
                                    total_duration, word_budget)
from core.explainer.understand import arc_role, select_vision_shots

FFMPEG = shutil.which("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg required")


def _video(tmp_path, name="ep.mp4", seconds=6, size="320x240",
           audio=True, colors=("red", "green", "blue")):
    path = tmp_path / name
    per = seconds / len(colors)
    inputs, filters = [], []
    for i, color in enumerate(colors):
        inputs += ["-f", "lavfi", "-i",
                   f"color=c={color}:s={size}:r=10:d={per}"]
        filters.append(f"[{i}:v]")
    filter_complex = "".join(filters) + \
        f"concat=n={len(colors)}:v=1:a=0[v]"
    args = [FFMPEG, "-y"] + inputs
    if audio:
        args += ["-f", "lavfi", "-i",
                 f"sine=frequency=440:duration={seconds}"]
    args += ["-filter_complex", filter_complex, "-map", "[v]"]
    if audio:
        args += ["-map", f"{len(colors)}:a", "-c:a", "aac", "-shortest"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(args, check=True, capture_output=True, text=True)
    return str(path)


def _fake_analysis(shots, duration=120.0):
    from core.explainer.analysis import Analysis
    return Analysis(source="ep.mp4", content_hash="x",
                    probe={"duration": duration, "has_audio": True},
                    shots=shots)


def _shot(i, start, end, **kw):
    shot = {"id": f"shot_{i:04d}", "index": i, "start": start, "end": end,
            "duration": end - start, "motion": 0.2, "brightness": 0.5,
            "sharpness": 0.8, "faces": 1, "audio_energy": 0.5,
            "dialogue": "", "dialogue_words": 0, "visual": "",
            "characters": [], "importance": 0.0, "hash": i * 12345,
            "keyframe": f"/tmp/k{i}.jpg", "keyframe_unique": True,
            "crop_center_x": 0.5}
    shot.update(kw)
    return shot


# ------------------------------------------------------------- shot cuts
def test_boundaries_synthetic_cuts():
    times = [i * 0.25 for i in range(80)]          # 20 s at 4 fps
    diffs = [2.0] * 80
    diffs[20] = 90.0                                # cut at 5 s
    diffs[48] = 80.0                                # cut at 12 s
    cuts = boundaries_from_diffs(times, diffs, 20.0)
    assert cuts == [5.0, 12.0]


def test_boundaries_adaptive_to_motion():
    # High-motion scene: constant large diffs must not shatter into shots,
    # but one huge cut still registers.
    times = [i * 0.25 for i in range(80)]
    diffs = [30.0 + (i % 3) for i in range(80)]
    diffs[40] = 160.0
    cuts = boundaries_from_diffs(times, diffs, 20.0)
    assert cuts == [10.0]


def test_boundaries_min_shot_and_edges():
    times = [i * 0.25 for i in range(40)]
    diffs = [2.0] * 40
    diffs[1] = 99.0      # too early
    diffs[20] = 99.0
    diffs[21] = 99.0     # inside min shot of previous
    diffs[39] = 99.0     # too close to end
    assert boundaries_from_diffs(times, diffs, 10.0) == [5.0]


def test_keyframe_dedupe():
    hashes = [0b1010, 0b1011, 0b1111000011110000, 0b1111000011110001, 0]
    assert dedupe_keyframes(hashes, max_distance=2) == \
        [True, False, True, False, True]


def test_group_words():
    words = [{"start": 0.0, "end": 0.3, "text": "Bam"},
             {"start": 0.35, "end": 0.6, "text": "wait"},
             {"start": 2.0, "end": 2.4, "text": "Rachel"}]
    segments = group_words(words)
    assert [s["text"] for s in segments] == ["Bam wait", "Rachel"]


# ------------------------------------------------------------------ beats
def test_beat_selection_order_and_coverage():
    shots = [_shot(i, i * 4.0, i * 4.0 + 4.0,
                   dialogue_words=(20 if i % 5 == 0 else 0),
                   motion=0.9 if i % 5 == 0 else 0.05)
             for i in range(30)]                    # 120 s episode
    beats = select_beats(_fake_analysis(shots), target_seconds=60)
    starts = [b["shot"]["start"] for b in beats]
    assert starts == sorted(starts)                 # story order
    assert len(beats) == 10
    assert starts[0] < 24 and starts[-1] > 96       # whole-episode coverage
    assert beats[0]["role"] == "hook"
    assert beats[-1]["role"] == "cliffhanger"
    assert beats[-2]["role"] == "climax"


def test_arc_roles():
    assert [arc_role(i, 7) for i in range(7)] == [
        "hook", "setup", "setup", "escalation", "escalation",
        "climax", "cliffhanger"]


def test_vision_sampling_coverage():
    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0) for i in range(60)]
    for shot in shots:
        shot["importance"] = 1.0 if shot["index"] < 5 else 0.4
    chosen = select_vision_shots(shots, limit=10)
    assert len(chosen) == 10
    assert chosen[-1]["start"] > 400                # not all from the start


# ----------------------------------------------------------------- script
def test_word_budget_and_timing_math():
    assert word_budget(60) == 150                   # 150 wpm
    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0,
                   dialogue="Bam calls out to Rachel in the dark tower "
                            "while the gate begins to open slowly now",
                   dialogue_words=15) for i in range(6)]
    analysis = _fake_analysis(shots, duration=60.0)
    beats = select_beats(analysis, target_seconds=36)
    lines = generate_narration(beats, 36, provider=None, series="Tower")
    assert len(lines) == len(beats)
    assert all(line["text"] for line in lines)
    segments = plan_segments(beats, lines, 36, source_duration=60.0)
    assert abs(sum(s["duration"] for s in segments) - 36) < 8
    for seg in segments:                            # slices inside source
        assert 0 <= seg["in"] < seg["out"] <= 60.0
        assert 0.5 <= seg["speed"] <= 1.6
    measured = [s["duration"] - 0.4 for s in segments]
    refit = refit_segments([dict(s) for s in segments], measured, 60.0)
    assert refit[0]["timeline_start"] == 0.0
    assert total_duration(refit) < sum(s["duration"] for s in refit)


def test_narration_rejects_invented_names():
    class InventingProvider:
        def generate_text(self, prompt, system_prompt=None):
            return json.dumps({"lines": [
                "Zorath the dragon king destroys the moon palace tonight "
                "while everyone watches in total horror and disbelief."
            ] * 3})

    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0,
                   dialogue="Bam waits by the gate for Rachel to return",
                   dialogue_words=9) for i in range(3)]
    beats = select_beats(_fake_analysis(shots, 30.0), target_seconds=18)
    lines = generate_narration(beats, 18, provider=InventingProvider(),
                               series="Tower of God")
    assert all("Zorath" not in line["text"] for line in lines)


def test_normalize_dialogue_names():
    from core.ai.characters import parse_character_bible
    from core.explainer.understand import normalize_dialogue_names
    analysis = _fake_analysis([_shot(
        0, 0, 5, dialogue="BAM asks CUN why RAC RORES at Bem")])
    analysis.dialogue = [{"start": 0, "end": 5,
                          "text": "BAM asks CUN why RAC RORES at Bem"}]
    bible = parse_character_bible(
        "Bam: dark-haired boy; Khun: blue-haired boy; Rak: crocodile")
    normalize_dialogue_names(analysis, bible)
    # Phonetic repair: CUN -> Khun (same consonant skeleton kn).
    assert analysis.dialogue[0]["text"] == \
        "Bam asks Khun why Rak Rores at Bam"


def test_ollama_proxy_env_sanitized(monkeypatch):
    from core.ai.ollama_provider import _sanitize_proxy_env
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1,[::1],example.com")
    _sanitize_proxy_env()
    import os
    assert os.environ["NO_PROXY"] == "localhost,127.0.0.1,example.com"


def test_vision_batching_with_fake_provider():
    from core.explainer.understand import describe_keyframes

    class FakeVision:
        def __init__(self):
            self.calls = []

        def generate_with_images(self, prompt, image_paths,
                                 system_prompt=None):
            self.calls.append(list(image_paths))
            return "\n".join(
                f"{i + 1}: Bam stands before a glowing gate, tense."
                for i in range(len(image_paths)))

    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0) for i in range(6)]
    analysis = _fake_analysis(shots, duration=60.0)
    provider = FakeVision()
    described = describe_keyframes(analysis, provider, series="Tower",
                                   limit=4, batch=2)
    assert described == 4
    assert len(provider.calls) == 2
    assert sum(1 for s in shots if s["visual"]) == 4


def test_captions_karaoke_ass():
    segments = [{"duration": 5.0, "narration_seconds": 4.5,
                 "narration": "Bam reaches for Rachel but the gate closes"}]
    ass = build_ass(segments, 1280, 720, title="Tower of God")
    assert "\\k" in ass and "Tower of God" in ass and "Caption" in ass


# ------------------------------------------------------------- integration
@needs_ffmpeg
def test_analyze_synthetic_cuts_and_cache(tmp_path):
    path = _video(tmp_path, seconds=9)
    cache = str(tmp_path / "cache")
    first = analyze_video(path, cache_dir=cache, transcribe=False)
    assert first.probe["duration"] == pytest.approx(9, abs=0.6)
    assert len(first.shots) == 3                    # red/green/blue
    assert all(s["keyframe"] for s in first.shots)
    assert first.audio_map["rms_db"]
    second = analyze_video(path, cache_dir=cache, transcribe=False)
    assert second.from_cache is True
    assert len(second.shots) == 3


@needs_ffmpeg
def test_analyze_no_audio_and_vertical(tmp_path):
    path = _video(tmp_path, name="vert.mp4", seconds=4, size="240x320",
                  audio=False, colors=("red", "blue"))
    analysis = analyze_video(path, cache_dir=str(tmp_path / "c"),
                             transcribe=True)
    assert analysis.probe["has_audio"] is False
    assert analysis.probe["height"] > analysis.probe["width"]
    assert any("no audio" in w for w in analysis.warnings)
    assert analysis.dialogue == []


@needs_ffmpeg
def test_analyze_silent_audio(tmp_path):
    path = tmp_path / "silent.mp4"
    subprocess.run([FFMPEG, "-y", "-f", "lavfi", "-i",
                    "color=c=navy:s=320x240:r=10:d=3", "-f", "lavfi",
                    "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(path)],
                   check=True, capture_output=True, text=True)
    analysis = analyze_video(str(path), cache_dir=str(tmp_path / "c"),
                             transcribe=False)
    assert analysis.audio_map["silences"]           # whole file silent
    assert len(analysis.shots) >= 1


def test_corrupt_and_missing_inputs(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video at all" * 100)
    with pytest.raises(ExplainerError):
        probe_media(str(bad))
    with pytest.raises(ExplainerError):
        analyze_video(str(tmp_path / "missing.mp4"), transcribe=False)


@needs_ffmpeg
def test_short_video_rejected(tmp_path):
    path = _video(tmp_path, seconds=0.6, colors=("red",))
    with pytest.raises(ExplainerError):
        analyze_video(path, cache_dir=str(tmp_path / "c"),
                      transcribe=False)


@needs_ffmpeg
def test_end_to_end_explainer(tmp_path, monkeypatch):
    monkeypatch.setenv("ANIME_DATA_DIR", str(tmp_path / "data"))
    path = _video(tmp_path, seconds=18,
                  colors=("red", "green", "blue", "yellow", "purple",
                          "orange"))
    from core.explainer import ExplainerOptions, explain_video
    result = explain_video(
        path, str(tmp_path / "out"),
        ExplainerOptions(target_seconds=18, aspects=("16:9", "9:16"),
                         series="Colour Tower", provider="none", vision=False, transcribe=False,
                         allow_ungrounded=True))
    assert len(result.outputs) == 2
    for output in result.outputs:
        info = probe_media(output["path"])
        assert info["has_audio"] and info["duration"] > 8
    assert (tmp_path / "out").glob("*project.json")
    project = json.loads(open(result.project_path).read())
    timeline = project["settings"]["sequences"]["seq1"]["timeline"]
    roles = {clip["role"] for clip in timeline["clips"]}
    assert {"video", "audio", "caption"} <= roles
    assert result.report["beats"][0]["role"] == "hook"
    assert result.report["beats"][-1]["role"] == "cliffhanger"


# ------------------------------------------- trained checker + audio
def test_playbook_checker_catches_repetition_and_shout():
    from core.explainer.script import (check_explainer_lines,
                                        load_explainer_playbook)
    assert "one voice" in load_explainer_playbook().lower()
    a = ("Bam, realizing the severity of Rachel's warning, feels a "
         "pang of unease, understanding the stakes they face.")
    b = ("Bam, realizing the impact of Rachel's warning, feels a "
         "pang of unease, understanding the stakes they face and "
         "wondering how they'll navigate.")
    issues = check_explainer_lines([a, b])
    assert issues[1] == ["repeated_sentiment:0"]
    shout = check_explainer_lines(
        ["Bam Whispers WHERE AM I, THIS Place Feels Endless."])
    assert "shouty_caps" in shout[0]
    meta = check_explainer_lines(["In this scene Bam waits by the gate."])
    assert "meta" in meta[0]
    phrase = check_explainer_lines([
        "Khun warns Bam that survival now depends on his own strength.",
        "Rachel leaves, and survival now depends on his own strength."])
    assert phrase[1] and phrase[1][0].startswith("repeated_")


def test_fallback_line_not_shouty():
    from core.explainer.script import _fallback_line
    beat = {"role": "setup", "shot": {
        "dialogue": "Bam Whispers WHERE AM I, THIS Place Feels "
                    "Endless AND Rachel IS Gone.",
        "visual": "", "characters": ["Bam", "Rachel"]}}
    assert _fallback_line(beat, "Tower of God", 14) == \
        "Where am I, this place feels endless and Rachel is gone."


def test_original_audio_defaults_to_mute():
    from core.explainer import ExplainerOptions
    from core.explainer.render import DEFAULT_ORIGINAL_AUDIO
    assert DEFAULT_ORIGINAL_AUDIO == "mute"
    assert ExplainerOptions().original_audio == "mute"


def _band_mean_db(path, lo=900, hi=1100):
    """FFT bin energy in [lo,hi] Hz relative to full scale (dB)."""
    import numpy as np
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-ac", "1",
         "-ar", "48000", "-f", "s16le", "-"],
        capture_output=True, check=True).stdout
    samples = np.frombuffer(raw, dtype=np.int16).astype(float) / 32768.0
    if not len(samples):
        return -99.0
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples)))) ** 2
    freqs = np.fft.rfftfreq(len(samples), 1 / 48000)
    band = spectrum[(freqs >= lo) & (freqs <= hi)].sum()
    # Parseval-ish scaling: sine at amplitude A -> band energy ~ A^2/2
    power = band / (len(samples) ** 2 / 4)
    return float(10 * np.log10(power)) if power > 0 else -99.0


@needs_ffmpeg
def test_original_dialogue_absent_mute_and_inaudible_duck(tmp_path):
    """Regression: double sound. Loud 1 kHz 'original dialogue' tone +
    250 Hz narration; dialogue-band (900-1100 Hz) energy must vanish
    in mute and sit >=28 dB below narration band in duck."""
    from core.explainer.render import assemble
    seg = tmp_path / "seg.mp4"
    subprocess.run(
        [FFMPEG, "-y", "-f", "lavfi", "-i",
         "color=c=blue:s=320x240:r=10:d=4", "-f", "lavfi", "-i",
         "sine=frequency=1000:duration=4", "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest", str(seg)], check=True, capture_output=True)
    narr = tmp_path / "narr.wav"
    subprocess.run(
        [FFMPEG, "-y", "-f", "lavfi", "-i",
         "sine=frequency=250:duration=3.6", "-c:a", "pcm_s16le",
         str(narr)], check=True, capture_output=True)
    segments = [{"duration": 4.0, "narration_seconds": 3.6,
                 "narration": "Bam climbs the tower with Rachel today",
                 "transition": "dissolve"}]
    outs = {}
    for mode in ("mute", "duck"):
        out = tmp_path / f"out_{mode}.mp4"
        assemble([seg], segments, [narr], str(out), 320, 240,
                 original_audio=mode, work_dir=tmp_path)
        outs[mode] = out
    mute_band = _band_mean_db(outs["mute"])
    duck_band = _band_mean_db(outs["duck"])
    narr_band = _band_mean_db(outs["mute"], lo=200, hi=320)
    assert mute_band < -60.0, mute_band          # original absent
    assert narr_band - duck_band >= 28.0, (narr_band, duck_band)


def test_sentence_initial_words_are_not_entities():
    from core.storycore.factuality import check_line
    issues = check_line(
        "The pressure keeps building, and every choice now costs more.",
        "No dialogue; fast action on screen.")
    assert not [i for i in issues if i.startswith("unsupported_entity")]
    # Mid-sentence invented name still caught.
    issues = check_line(
        "Suddenly Zorath appears and changes everything for everyone here.",
        "No dialogue; fast action on screen.")
    assert any(i.startswith("unsupported_entity") for i in issues)


def test_fallback_lines_vary_across_beats():
    from core.explainer.script import _fallback_line
    beat = {"role": "escalation",
            "shot": {"id": "s", "dialogue": "", "visual": "",
                     "characters": []}}
    lines = {_fallback_line(beat, "Hero", 14, variant=i)
             for i in range(8)}
    assert len(lines) == 8


def test_video_motion_does_not_freeze_first_frame(tmp_path):
    """Auto Edit punch-in on a video clip must keep frames moving."""
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        return
    from core.editor.model import Timeline, TimelineClip
    from core.editor.render import render_timeline
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", "testsrc2=size=320x180:rate=30:duration=3",
         "-c:v", "libx264", str(src)], check=True)
    clip = TimelineClip(source_path=str(src), start=0.0, duration=3.0,
                        track=0, name="Scene", media_type="video")
    clip.scale_keyframes = [{"time": 0.0, "value": 1.0},
                            {"time": 3.0, "value": 1.12}]
    clip.position_keyframes = [{"time": 0.0, "x": -10.0, "y": 0.0},
                               {"time": 3.0, "x": 10.0, "y": 0.0}]
    out = tmp_path / "out.mp4"
    render_timeline(Timeline(clips=[clip]), str(out),
                    {"width": 320, "height": 180, "fps": 30})
    frames = []
    for t in (0.5, 2.5):
        frame = tmp_path / f"f{t}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t),
                        "-i", str(out), "-frames:v", "1", str(frame)],
                       check=True)
        frames.append(frame.read_bytes())
    assert frames[0] != frames[1], "video froze on first frame"


# ------------------------------------------- narration-picture grounding
def test_evidence_issues_reject_invented_sword_and_rival():
    from core.explainer.script import evidence_issues
    # The Hero defect: sword duel narrated over "fast action" evidence.
    issues = evidence_issues(
        "The hero draws his sword, ready to confront the rival.",
        "No dialogue; fast action on screen.")
    assert any(i.startswith("unsupported_concrete") and "sword" in i
               for i in issues)
    # Same concrete nouns pass when the beat evidence shows them.
    ok = evidence_issues(
        "The man stands alone in the dust before the city skyline.",
        "WHO: a man | ACTION: standing still | SETTING: dusty arena, "
        "city skyline | OBJECTS: none | EMOTION: tense")
    assert ok == []


def test_generate_narration_falls_back_to_visual_not_invention():
    class SwordProvider:
        def generate_text(self, prompt, system_prompt=None):
            return ("The hero grips his sword and charges the rival "
                    "across the arena.")

    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0,
                   visual="WHO: an old woman and a man | ACTION: "
                          "walking slowly, holding a glowing orb | "
                          "SETTING: stone bridge at sunset | "
                          "OBJECTS: glowing orb | EMOTION: sorrowful")
             for i in range(3)]
    beats = select_beats(_fake_analysis(shots, 30.0), target_seconds=18)
    lines = generate_narration(beats, 18, provider=SwordProvider(),
                               series="Hero")
    assert all("sword" not in line["text"] for line in lines)
    assert all("rival" not in line["text"] for line in lines)


def test_describe_beats_grounds_selected_beats(tmp_path):
    from core.explainer.understand import beat_grounding, describe_beats

    class FakeVision:
        def __init__(self):
            self.calls = 0

        def generate_with_images(self, prompt, image_paths,
                                 system_prompt=None):
            self.calls += 1
            assert "WHO:" in prompt and "Never invent" in prompt
            return ("WHO: a man | ACTION: standing in dust | "
                    "SETTING: arena, city skyline | OBJECTS: none | "
                    "EMOTION: tense")

    shots = [_shot(i, i * 10.0, i * 10.0 + 10.0,
                   keyframe=str(tmp_path / f"k{i}.jpg"))
             for i in range(6)]
    analysis = _fake_analysis(shots, duration=60.0)
    beats = select_beats(analysis, target_seconds=18)
    provider = FakeVision()
    described = describe_beats(analysis, beats, provider, series="Hero")
    assert described == len(beats) == provider.calls
    assert beat_grounding(beats)["coverage"] == 1.0


@needs_ffmpeg
def test_ungrounded_explainer_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("ANIME_DATA_DIR", str(tmp_path / "data"))
    path = _video(tmp_path, seconds=18,
                  colors=("red", "green", "blue", "yellow", "purple",
                          "orange"))
    from core.explainer import ExplainerOptions, explain_video
    # No dialogue, no vision provider: refuse instead of inventing.
    with pytest.raises(ExplainerError, match="ungrounded"):
        explain_video(
            path, str(tmp_path / "out"),
            ExplainerOptions(target_seconds=18, series="Colour Tower",
                             provider="none", vision=False,
                             transcribe=False))


@needs_ffmpeg
def test_describe_beats_montage_one_call(tmp_path):
    from core.explainer.understand import describe_beats
    path = _video(tmp_path, seconds=18,
                  colors=("red", "green", "blue", "yellow", "purple",
                          "orange"))
    shots = [_shot(i, i * 3.0, i * 3.0 + 3.0,
                   keyframe=str(tmp_path / f"k{i}.jpg"))
             for i in range(6)]
    analysis = _fake_analysis(shots, duration=18.0)
    analysis.source = path
    beats = select_beats(analysis, target_seconds=18)

    class FakeMontage:
        def __init__(self):
            self.calls = 0

        def generate_with_images(self, prompt, image_paths,
                                 system_prompt=None):
            self.calls += 1
            assert len(image_paths) == 1
            return "\n".join(
                f"{i + 1}: WHO: nobody | ACTION: colour field | "
                "SETTING: abstract | OBJECTS: none | EMOTION: flat"
                for i in range(len(beats)))

    provider = FakeMontage()
    described = describe_beats(analysis, beats, provider, montage=True)
    assert provider.calls == 1
    assert described == len(beats)


def test_visual_sentence_speakable_and_name_sanitizer():
    from core.explainer.script import _visual_sentence
    from core.explainer.understand import _sanitize_visual_names
    text = _visual_sentence(
        "WHO: <Hero> | ACTION: <Hero stands still, looking around "
        "the city>; EMOTION: <determined>.", "hook")
    assert text == "Hero stands still, looking around the city."
    assert "WHO" not in text and "<" not in text
    cleaned = _sanitize_visual_names(
        "WHO: Alice | ACTION: Alice walks at night.", [], "Hero")
    assert "Alice" not in cleaned


def test_no_truncated_or_gibberish_lines():
    from core.explainer.script import (check_explainer_lines,
                                       _normalize_identity,
                                       _trim_words, _visual_sentence)
    issues = check_explainer_lines([
        "His expression is.",
        "Conveying a sense of stillness and.",
        "Hero character, castle character stands still.",
        "The hero turns toward the city."])
    assert "truncated_ending" in issues[0]
    assert "truncated_ending" in issues[1]
    assert "gibberish_subject" in issues[2]
    assert issues[3] == []
    out = _trim_words(
        "The hero turns his head from left to right showing his "
        "profile and his expression is neutral and calm today", 12)
    assert not out.rstrip(".").endswith((" is", " and", " his"))
    text = _visual_sentence(
        "WHO: <Hero character>, castle, trees, mountains | "
        "ACTION: <Hero character stands still, then slowly turns "
        "to face the castle> | SETTING: <a castle in a green "
        "landscape> | EMOTION: <serene>.", "cliffhanger")
    assert "castle character" not in text
    assert "Hero character" not in text
    assert _normalize_identity(
        "The lone figure walks. A man runs.") == \
        "The hero walks. the hero runs."


def test_hard_subcuts_split_long_pseudo_shot():
    from core.explainer.analysis import boundaries_from_diffs
    # High-motion anime: median diff ~11, local MAD huge, but diffs
    # of 55 are real sub-cuts inside one pseudo-shot.
    times = [i * 0.25 for i in range(160)]
    diffs = [11.0] * 160
    for idx in (40, 80, 120):
        diffs[idx] = 55.0
    cuts = boundaries_from_diffs(times, diffs, 40.0)
    assert len(cuts) >= 3


def test_slice_never_extends_into_neighbour_footage():
    from core.explainer.script import _fit_slice
    seg = _fit_slice({"start": 50.0, "end": 53.0}, 6.0, 147.0)
    assert seg["in"] >= 50.0 and seg["out"] <= 53.0


def test_refit_duration_span_speed_agree():
    from core.explainer.script import refit_segments
    segs = [{"in": 72.0, "out": 73.8, "duration": 5.0, "speed": 0.5,
             "shot_start": 72.0, "shot_end": 76.2}]
    out = refit_segments(segs, [6.0], 147.0)
    seg = out[0]
    assert seg["in"] >= 72.0 and seg["out"] <= 76.2
    assert abs((seg["out"] - seg["in"]) / seg["duration"]
               - seg["speed"]) < 0.02
