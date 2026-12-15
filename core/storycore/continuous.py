"""Continuous full-length narration: one voice track matched to scene timing."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from core.ffmpeg_utils import probe, run_ffmpeg
from core.project import Project
from core.storycore.memory import StoryMemory
from core.storycore.narration import synthesize_lines
from core.storycore.schema import NarrationLine
from core.editor.model import Timeline, TimelineClip
from core.storycore.script import SYSTEM
from core.storycore.factuality import check_line


def clean_transcript(text: str) -> str:
    import re
    words = text.replace("...", " ").split()
    cleaned = []
    for word in words:
        if cleaned and word.lower().strip(".,!?") == cleaned[-1].lower().strip(".,!?"):
            continue
        cleaned.append(word)
    text = " ".join(cleaned)
    text = re.sub(r"\b(Hmm|Ah|Oh|Um|Uh)\b[ ,]*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _scene_text(provider, scene, target_words: int, memory) -> str:
    shots = [shot for shot in memory.shots
             if scene.start <= shot.start <= scene.end]
    visual = " ".join(shot.visual for shot in shots if shot.visual)[:1500]
    evidence = clean_transcript(scene.summary)
    prompt = (
        f"Write a continuous documentary-style anime recap narration for this "
        f"scene. Target exactly {target_words} words. Use only this evidence.\n"
        f"Time: {scene.start:.1f}-{scene.end:.1f}s\n"
        f"Dialogue and events (the only source of truth): {evidence}\n"
        f"Visual notes: {visual}\n"
        "Every name, number and event must appear in the dialogue above. "
        "Do not invent anything. Return only narration text, no headings.")
    try:
        text = provider.generate_text(prompt, system_prompt=SYSTEM).strip()
        if text:
            return text
    except Exception:
        pass
    import re
    fallback = clean_transcript(scene.summary)
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", fallback) if part.strip()]
    fallback = " ".join(sentences[:2])
    words = fallback.split()
    return " ".join(words[:80]) if words else ""


def write_continuous_lines(memory: StoryMemory, provider,
                           skip_intro: float = 75.0,
                           skip_outro: float = 90.0,
                           words_per_second: float = 2.2
                           ) -> List[NarrationLine]:
    if not memory.shots:
        raise ValueError("No shots detected in episode; cannot write narration")
    duration = max(shot.end for shot in memory.shots)
    # Scale intro/outro skips to duration: fixed 75s+90s skips made any
    # video under ~3 minutes produce zero narration lines.
    skip_intro = min(skip_intro, duration * 0.08)
    skip_outro = min(skip_outro, duration * 0.08)
    end_limit = duration - skip_outro
    lines = []
    for scene in memory.scenes:
        start = max(scene.start, skip_intro)
        end = min(scene.end, end_limit)
        if end - start < 5:
            continue
        words = max(20, int((end - start) * words_per_second))
        text = clean_transcript(_scene_text(provider, scene, words, memory))
        if not text:
            continue
        if check_line(text, scene.summary):
            raw = " ".join(scene.summary.split())
            try:
                revised = provider.generate_text(
                    "Rewrite this noisy anime transcript into clean, factual "
                    "documentary narration in two sentences. Do not invent. "
                    "Return narration text only.\n" + raw,
                    system_prompt=SYSTEM).strip()
            except Exception:
                revised = ""
            if revised and not check_line(revised, scene.summary):
                text = revised
            else:
                text = raw
        text = text.strip()
        if text and text[-1] not in ".!?":
            text += "."
        parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
        if parts:
            text = " ".join(dict.fromkeys(parts))
        if text and text[-1] not in ".!?":
            text += "."
        lines.append(NarrationLine(
            f"cont_{len(lines) + 1:03d}", text, end - start,
            characters=list(scene.characters), beat=scene.id))
    return lines


def fit_audio(source: str, target: float, out_path: str) -> str:
    actual = float(probe(source).get("duration", 0.0) or 0.0)
    if actual <= 0 or target <= 0:
        raise RuntimeError(f"Bad audio duration for {source}")
    factor = actual / target
    # Never drag narration into slow motion. Keep speech natural.
    factor = max(0.90, min(1.15, factor))
    filters = [f"atempo={factor:.5f}"]
    filters.append(f"apad=pad_dur={target:.3f}")
    filters.append(f"atrim=0:{target:.3f}")
    filters.append("asetpts=PTS-STARTPTS")
    run_ffmpeg(["-y", "-i", source, "-filter:a", ",".join(filters),
                "-t", f"{target:.3f}", str(out_path)])
    fitted = float(probe(str(out_path)).get("duration", 0.0) or 0.0)
    if abs(fitted - target) > 0.15:
        raise RuntimeError(
            f"Fitted audio duration {fitted:.3f}s != target {target:.3f}s")
    return str(out_path)


def build_continuous(video_path: str, memory: StoryMemory, lines,
                     project: Project, out_dir: str,
                     total_duration: float = 0.0) -> list:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    targets = {line.id: line.target_seconds for line in lines}
    narration = synthesize_lines(lines, project, str(out / "narration"))
    for line in lines:
        line.target_seconds = targets[line.id]
    fitted = []
    scene_by_id = {scene.id: scene for scene in memory.scenes}
    for line, row in zip(lines, narration):
        scene = scene_by_id.get(line.beat)
        if scene is None:
            continue
        start = max(75.0, scene.start)
        target = max(0.5, scene.end - start)
        path = out / f"scene_{line.beat}_{line.id}.mp3"
        fit_audio(row["path"], target, str(path))
        fitted.append({"line_id": line.id, "path": str(path),
                       "start": start, "duration": target})
    (out / "continuous.json").write_text(json.dumps(fitted, indent=2),
                                        encoding="utf-8")
    return fitted


def caption_chunks(text: str, max_chars: int = 90):
    import re
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
    chunks, current = [], ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 <= max_chars:
            current = (current + " " + sentence).strip()
        else:
            if current:
                chunks.append(current)
            while len(sentence) > max_chars:
                cut = sentence.rfind(" ", 0, max_chars)
                cut = cut if cut > 20 else max_chars
                chunks.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            current = sentence
    if current:
        chunks.append(current)
    return chunks or [text[:max_chars]]


def run_continuous(video_path: str, provider, out_dir: str) -> dict:
    from datetime import datetime
    log_path = Path(out_dir) / "continuous_stages.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    def stage(name):
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now().isoformat()} {name}\n")
            handle.flush()
    stage("start")
    from core.storycore.ingest import ingest_episode
    from core.storycore.render import render_recap
    report = ingest_episode(video_path, use_cache=True)
    stage("ingest")
    # Transcription/character enrichment: without it scene summaries are
    # empty and narration would be invented from no evidence.
    from core.storycore.perceive import enrich_episode
    enrich_episode(report.cache_path)
    stage("enrich")
    import json
    data = json.loads(Path(report.cache_path).read_text(encoding="utf-8"))
    memory = StoryMemory.from_dict(data["memory"])
    evidence = sum(len((scene.summary or "").split())
                   for scene in memory.scenes)
    if evidence < 20:
        raise RuntimeError(
            "No transcript evidence found for this episode (silent or "
            "untranscribable audio). Refusing to invent a recap.")
    lines = write_continuous_lines(memory, provider)
    stage(f"script lines={len(lines)}")
    if not lines or not any(line.text.strip() for line in lines):
        raise RuntimeError(
            "Narration generation produced no lines. Check the AI "
            "provider connection and try again.")
    project = Project(name=Path(video_path).stem)
    project.settings["tts_rate"] = "+0%"
    fitted = build_continuous(video_path, memory, lines, project, out_dir,
                              total_duration=data["duration"])
    stage(f"tts fitted={len(fitted)}")
    last_end = max((row["start"] + row["duration"] for row in fitted), default=0.0)
    tail = data["duration"] - last_end
    if tail > 5.0:
        try:
            closing = provider.generate_text(
                "Write a closing recap narration for this anime episode. "
                "Summarize the unresolved conflict without inventing facts. "
                f"Target {int(tail * 2.2)} words. Return narration text only.",
                system_prompt=SYSTEM).strip()
        except Exception:
            closing = ""
        if not closing:
            closing = ("The episode ends with the conflict unresolved. "
                       "The next chapter will decide what happens next.")
        outro = NarrationLine("outro", closing, tail)
        outro_rows = synthesize_lines([outro], project, str(Path(out_dir) / "outro"))
        outro_path = Path(out_dir) / "outro_fit.mp3"
        fit_audio(outro_rows[0]["path"], tail, str(outro_path))
        fitted.append({"line_id": "outro", "path": str(outro_path),
                       "start": last_end, "duration": tail})
        lines.append(outro)
        stage(f"outro filled tail={tail:.1f}s")
    timeline = Timeline()
    timeline.add(TimelineClip(video_path, 0, data["duration"], track=0,
                              media_type="video", role="video"))
    timeline.add(TimelineClip(
        video_path, 0, data["duration"], track=2, media_type="audio",
        role="audio", name="Original bed", audio_bus="music",
        volume=0.12, duck=True, duck_level=0.45))
    for line, row in zip(lines, fitted):
        timeline.add(TimelineClip(row["path"], row["start"],
                                  row["duration"], track=2,
                                  media_type="audio", role="audio",
                                  audio_bus="dialogue"))
        chunks = caption_chunks(line.text)
        cursor = row["start"]
        total_chars = sum(len(chunk) for chunk in chunks) or 1
        for chunk in chunks:
            span = row["duration"] * len(chunk) / total_chars
            timeline.add(TimelineClip(
                "", cursor, max(0.4, span), track=3,
                media_type="caption", role="caption", text=chunk))
            cursor += span
    timeline._sort()
    stage(f"timeline clips={len(timeline.clips)}")
    class Result:
        pass
    result = Result()
    result.timeline = timeline
    out = str(Path(out_dir) / "continuous_full.mp4")
    stage("render start")
    from core.ffmpeg_utils import probe as _probe
    info = _probe(video_path)
    width = int(info.get("width", 1280) or 1280)
    height = int(info.get("height", 720) or 720)
    stage(f"render size={width}x{height} out={out}")
    rendered = render_recap(result, out, width=width, height=height)
    for attempt in range(2):
        gaps = detect_silences(out)
        if not gaps:
            break
        stage(f"gap fill attempt {attempt + 1} gaps={len(gaps)}")
        for index, (start, end) in enumerate(gaps):
            span = max(1.0, end - start)
            scene = min(memory.scenes, key=lambda item: abs(
                (item.start + item.end) / 2 - (start + end) / 2))
            bridge_text = " ".join(scene.summary.split())
            if not bridge_text:
                bridge_text = "The story continues as the characters move forward."
            bridge_line = NarrationLine(
                f"bridge_{attempt}_{index}", bridge_text[:600], span)
            rows = synthesize_lines([bridge_line], project,
                                    str(Path(out_dir) / "bridges"))
            bridge_path = Path(out_dir) / f"bridge_{attempt}_{index}.mp3"
            fit_audio(rows[0]["path"], span, str(bridge_path))
            timeline.add(TimelineClip(str(bridge_path), start, span,
                                      track=2, media_type="audio",
                                      role="audio", audio_bus="dialogue"))
            timeline.add(TimelineClip("", start, span, track=3,
                                      media_type="caption", role="caption",
                                      text="The story continues."))
        rendered = render_recap(result, out, width=width, height=height)
    stage("render done")
    from core.ffmpeg_utils import run_ffmpeg as _ff
    normalized = out + ".norm.mp4"
    try:
        _ff(["-y", "-i", out, "-c:v", "copy",
             "-af", "aresample=async=1:first_pts=0,dynaudnorm=f=1000:g=31:p=0.95:m=8,loudnorm=I=-15:TP=-1.5:LRA=11",
             "-fflags", "+genpts", "-avoid_negative_ts", "make_zero",
             "-c:a", "aac", "-b:a", "160k", normalized])
        Path(normalized).replace(out)
        rendered["duration"] = float(_probe(out).get("duration", rendered["duration"]))
        stage("loudness normalized")
    except Exception:
        stage("loudness normalization failed")
    return {"lines": len(lines), "duration": rendered["duration"],
            "qc": rendered["qc"], "video": rendered["path"]}


def detect_silences(path: str, min_seconds: float = 3.0):
    import re, subprocess
    result = subprocess.run(
        ["ffmpeg", "-i", path, "-af",
         f"silencedetect=noise=-30dB:d={min_seconds}", "-f", "null", "-"],
        capture_output=True, text=True, check=False)
    starts = [float(v) for v in re.findall(r"silence_start: ([0-9.]+)", result.stderr)]
    ends = [float(v) for v in re.findall(r"silence_end: ([0-9.]+)", result.stderr)]
    return list(zip(starts, ends))
