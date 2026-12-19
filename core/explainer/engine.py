"""Explainer engine orchestration: episode in -> explained recap out.

Pipeline: analyze (cached) -> understand (vision sample + bible) ->
beats/script (grounded, factuality-gated) -> TTS (cached per line) ->
refit scene slices to measured narration -> render each aspect ->
editable Assemble project JSON + analysis report.

Every stage checkpoints to the work dir, so a cancelled/failed run resumes
where it stopped. Nothing is pushed or uploaded; the source video is the
user's own file and the output is transformative commentary over short
selected scenes.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.ai.characters import apply_character_bible, parse_character_bible
from core.explainer.analysis import (ExplainerError, Progress, analyze_video,
                                     check_cancel)
from core.explainer.render import render_explainer
from core.explainer.script import (apply_pronunciation, fix_grammar,
                                    generate_narration, hookify,
                                    plan_segments, refit_segments,
                                    select_beats, total_duration)
from core.explainer.understand import (attach_characters, beat_grounding,
                                       candidate_pool, describe_beats,
                                       describe_candidates_consensus,
                                       describe_keyframes,
                                       normalize_dialogue_names, score_shots,
                                       story_arc, story_map)
from core.ffmpeg_utils import probe
from core.paths import data_dir


@dataclass
class ExplainerOptions:
    target_seconds: float = 60.0
    aspects: Sequence[str] = ("16:9",)
    series: str = ""
    characters: str = ""           # bible spec "Bam: ...; Rachel: ..."
    provider: str = "ollama"       # ollama|mock|native|openai|...|none
    model: str = "qwen2.5vl:3b"
    vision: bool = True
    vision_limit: Optional[int] = None
    # Grounding gate: narration must be bound to per-beat vision or
    # dialogue evidence. Without it the script invents a generic duel
    # over whatever is actually on screen (the Hero defect).
    require_vision: bool = True
    allow_ungrounded: bool = False
    vision_width: int = 224
    frames_per_beat: int = 3
    vision_montage: bool = False  # one contact sheet, CPU-friendly
    transcribe: bool = True
    whisper_model: str = "small"
    language: Optional[str] = None
    original_audio: str = "mute"   # mute (default, one voice) | duck | keep
    bgm: str = ""
    vertical_mode: str = "crop"    # crop (smart) | blur
    tts_provider: str = ""         # "" = local-first factory default
    voice: str = ""
    use_cache: bool = True
    resume_script: bool = True
    # Quality Engine v4: "publishable" runs the self-review/repair
    # loop until the rubric gates pass or rounds run out; it never
    # claims publishable on a failing score. "standard" scores once.
    quality: str = "standard"      # standard | publishable
    max_repair_rounds: int = 2
    quality_threshold: float = 8.5
    judge_model: str = ""          # vision judge model ("" = same)
    # Consensus Engine v5: describe an oversampled candidate pool
    # twice independently, narrate only agreed facts, discard
    # ambiguous beats. On by default in publishable mode.
    consensus: bool = True
    consensus_model: str = ""      # second vision model ("" = auto)
    min_confidence: float = 0.45   # per-beat consensus floor
    # Independent CLIP verification (v6): a different model family
    # vetoes LLM facts and scores lines against real frames.
    clip_verify: bool = True
    clip_dir: str = ""             # "" = app data / $AAS_CLIP_DIR
    # Event graph + shot-level narration (v8): one clause per
    # shot, generated from and CLIP-verified against that shot
    # only. Synopsis is a prior for the central question only --
    # it never overrides visual evidence.
    event_graph: bool = True
    synopsis: str = ""
    # Human-in-the-loop review (v9): plan_only stops after the
    # beat sheet + review.json; approved_plan resumes rendering
    # from the human-approved script.
    candidate_keep: int = 40  # consensus pool after CLIP prefilter
    plan_only: bool = False
    approved_plan: str = ""
    # Temporal engine (v10): motion-classified action clauses,
    # word-visual slice alignment, verb verification. Narration
    # describes change over time, not a static frame.
    temporal: bool = True
    temporal_vision: bool = True  # ordered-frames START/CHANGE/END
    # Script-first (v12, default): story script from dialogue/
    # synopsis/bible first, footage searched per line -- how
    # professional recap editors work. "shot-first" is the old
    # v8-v11 clause pipeline, kept as a labeled DRAFT fallback:
    # it describes visuals, not plot, and cannot be publishable.
    mode: str = "script-first"  # script-first | shot-first


@dataclass
class ExplainerResult:
    source: str
    outputs: List[Dict[str, Any]] = field(default_factory=list)
    project_path: str = ""
    report_path: str = ""
    report: Dict[str, Any] = field(default_factory=dict)


def _provider(options: ExplainerOptions):
    if options.provider in ("", "none"):
        return None
    try:
        from core.ai.script import get_provider
        return get_provider(options.provider, options.model or None)
    except Exception:
        return None


def _synthesize(lines: List[Dict[str, Any]], work: Path,
                options: ExplainerOptions,
                progress: Progress,
                cancel: Optional[threading.Event]) -> List[Path]:
    """TTS per line, cached by text+voice hash; returns audio paths."""
    from core.audio.tts_factory import build_tts_engine
    from core.project import Project
    project = Project(name=options.series or "explainer")
    if options.tts_provider:
        project.settings["tts_provider"] = options.tts_provider
    if options.voice:
        project.settings["voice"] = options.voice
    engine = build_tts_engine(project)
    voice = options.voice or str(
        project.settings.get("voice", "en-US-AndrewNeural"))
    narr_dir = work / "narration"
    narr_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    pending: List[int] = []
    for i, line in enumerate(lines):
        perf = line.get("performance") or {}
        key = hashlib.sha256(
            f"{options.tts_provider}|{voice}|{line['text']}|"
            f"{perf.get('rate','')}|{perf.get('pitch','')}".encode()
        ).hexdigest()[:20]
        path = narr_dir / f"line_{key}.wav"
        paths.append(path)
        # Identical lines share one content-addressed file; synthesize
        # it once or parallel writers corrupt each other's WAV.
        if (not (path.is_file() and path.stat().st_size > 1024)
                and all(paths[j] != path for j in pending)):
            pending.append(i)

    async def run() -> None:
        semaphore = asyncio.Semaphore(3)

        async def one(index: int) -> None:
            async with semaphore:
                check_cancel(cancel)
                perf = lines[index].get("performance") or {}
                await engine.synthesize(
                    apply_pronunciation(lines[index]["text"]),
                    str(paths[index]), voice=voice,
                    rate=perf.get("rate", "-10%"),
                    pitch=perf.get("pitch", "+0Hz"),
                    style=perf.get("style", "documentary"))
                if progress:
                    progress("voice", 0.8 + 0.04 * (index + 1) / len(lines),
                             f"Narration {index + 1}/{len(lines)}")

        await asyncio.gather(*(one(i) for i in pending))

    if pending:
        asyncio.run(run())
    measured = []
    for path in paths:
        duration = float(probe(str(path)).get("duration") or 0.0)
        if duration <= 0:
            raise ExplainerError(f"TTS produced no audio: {path}")
        measured.append(duration)
    # Voice tempo (v5): Piper ignores rate and measured ~200 wpm in
    # v4. Measure each line and atempo it toward 150 wpm, then
    # re-measure so pacing gates see the truth.
    from core.explainer.consensus import measured_wpm, tempo_factor
    from core.ffmpeg_utils import run_ffmpeg
    for i, (line, path, duration) in enumerate(
            zip(lines, paths, measured)):
        words = len(str(line.get("text", "")).split())
        factor = tempo_factor(words, duration)
        line["wpm_before_tempo"] = measured_wpm(words, duration)
        if factor != 1.0:
            slowed = path.with_name(path.stem + f"_t{factor}.wav")
            if not (slowed.is_file() and slowed.stat().st_size > 1024):
                run_ffmpeg(["-y", "-v", "error", "-i", str(path),
                            "-filter:a", f"atempo={factor}",
                            str(slowed)])
            new_duration = float(
                probe(str(slowed)).get("duration") or 0.0)
            if new_duration > 0:
                paths[i] = slowed
                measured[i] = new_duration
        line["tempo_factor"] = factor
        line["wpm"] = measured_wpm(words, measured[i])
    for line, duration in zip(lines, measured):
        line["narration_seconds"] = round(duration, 3)
    return paths


def _save_project(source: str, segments: List[Dict[str, Any]],
                  lines: List[Dict[str, Any]],
                  narration_files: Sequence[Path], options: ExplainerOptions,
                  project_path: Path, analysis) -> None:
    """Editable Assemble project: video/narration/caption tracks."""
    from core.editor.model import Timeline, TimelineClip
    from core.project import (Audio, Dialogue, Project, Segment, Visual,
                              save_project)
    project = Project(name=options.series or Path(source).stem,
                      source_type="anime", source_files=[source])
    apply_character_bible(project, series=options.series,
                          spec=options.characters)
    width, height = (720, 1280) if list(options.aspects)[:1] == ["9:16"] \
        else (1280, 720)
    project.settings.update({
        "width": width, "height": height, "fps": 30,
        "caption_mode": "burn_in", "auto_duck": True,
        "explainer": {"target_seconds": options.target_seconds,
                      "aspects": list(options.aspects),
                      "original_audio": options.original_audio,
                      "source_duration": analysis.duration,
                      "shots": len(analysis.shots)},
    })
    timeline = Timeline(name="Explainer")
    cursor = 0.0
    for i, seg in enumerate(segments):
        line = lines[int(seg.get("beat", i))] \
            if int(seg.get("beat", i)) < len(lines) else lines[-1]
        first_of_beat = seg.get("narration_index", i) == \
            seg.get("beat", i) and bool(seg.get("narration"))
        shot = next((s for s in analysis.shots if s["id"] == seg["shot_id"]),
                    {})
        project.add_segment(Segment(
            id=i + 1,
            visual=Visual(type="clip", file=source,
                          start=seg["in"], end=seg["out"]),
            dialogue=[Dialogue(start=shot.get("start", seg["in"]),
                               end=shot.get("end", seg["out"]),
                               text=shot.get("dialogue", ""))]
            if shot.get("dialogue") else [],
            analysis=shot.get("visual", "") or line["evidence"],
            narration=line["text"] if first_of_beat else "",
            word_budget=line["words"],
            audio=Audio(
                file=str(narration_files[int(seg.get("beat", i))])
                if first_of_beat else "",
                duration=line.get("narration_seconds")
                if first_of_beat else None),
            characters=line.get("characters", []),
            source_label=f"beat {int(seg.get('beat', i)) + 1} "
                         f"({seg['role']}) shot {seg['shot_id']}",
            source_path=source))
        timeline.add(TimelineClip(
            source, cursor, seg["duration"], in_point=seg["in"], track=0,
            name=f"Scene {i + 1} {seg['role']}", media_type="video",
            role="video", speed=seg["speed"],
            duck=options.original_audio == "duck", duck_level=0.05,
            volume=0.0 if options.original_audio == "mute" else 1.0))
        if first_of_beat:
            timeline.add(TimelineClip(
                str(narration_files[int(seg.get("beat", i))]), cursor,
                float(line.get("narration_seconds")
                      or seg["duration"]),
                track=2, name=f"Narration {int(seg.get('beat', i)) + 1}",
                media_type="audio", role="audio",
                audio_bus="dialogue"))
            timeline.add(TimelineClip(
                "", cursor, float(seg.get("beat_duration")
                                  or seg["duration"]),
                track=3, name="Caption", media_type="caption",
                role="caption", text=line["text"]))
        cursor += seg["duration"]
    timeline.markers = [
        {"time": seg.get("timeline_start", 0.0),
         "name": f"{seg['role']} (src {seg['in']:.1f}s)",
         "color": "#ffd166"} for seg in segments]
    project.settings["sequences"] = {"seq1": {
        "name": "Explainer", "timeline": timeline.to_dict(),
        "settings": {"width": width, "height": height, "fps": 30}}}
    project.settings["active_sequence"] = "seq1"
    save_project(project, str(project_path))


def _apply_repairs(actions, *, beats, lines, segments, analysis,
                   provider, options, bible, progress, cancel):
    """Apply planned repairs in place; returns human-readable log.

    Deterministic repairs first (grammar/hook/shorten/retrim); beat
    replacement only to a shot with real evidence (cached vision or
    dialogue, or a fresh vision call) -- never to invented footage.
    """
    log: List[str] = []
    used_shots = {seg["shot_id"] for seg in segments}
    for action in actions:
        check_cancel(cancel)
        kind, idx = action["action"], action.get("beat")
        if kind in ("fix_captions", "fix_audio", "fix_editing"):
            log.append(f"{kind}: render parameters already enforce "
                       "caption/audio/editing gates on re-render")
            continue
        if idx is None or not (0 <= idx < len(lines)):
            # Global flaw: apply to every line where it fits.
            if kind == "rewrite_line":
                for line in lines:
                    line["text"] = fix_grammar(line["text"])
                    line["words"] = len(line["text"].split())
                log.append("rewrite_line: grammar/identity pass on "
                           "all lines")
            continue
        line = lines[idx]
        seg = next((x for x in segments if x.get("beat") == idx),
                   segments[min(idx, len(segments) - 1)])
        if kind in ("replace_beat", "retrim_slice") and \
                (len(segments) != len(lines)
                 or line.get("clause_clip")):
            # Shot-level clauses are CLIP-verified against their
            # own shot; repair must never swap in unverified
            # footage or a fresh LLM line (v8 first run did).
            log.append(f"beat {idx + 1}: {kind} skipped in "
                       "shot-level mode (shots are CLIP-verified)")
            continue
        if kind == "rewrite_hook":
            line["text"] = hookify(line["text"], line.get("evidence", ""))
            line["words"] = len(line["text"].split())
            log.append(f"beat {idx + 1}: hook rewritten with stakes")
        elif kind == "rewrite_line":
            new = fix_grammar(line["text"])
            # v8 shot-level clauses are CLIP-verified against their
            # own shot; an LLM rewrite would break that binding.
            if provider is not None and len(segments) == len(lines) \
                    and not line.get("clause_clip"):
                try:
                    raw = provider.generate_text(
                        "Rewrite this recap narration line. Keep ONLY "
                        "facts in the evidence, complete sentence, "
                        "present tense, name two visible things, "
                        f"about {max(8, line['words'])} words.\n"
                        f"Evidence: {line.get('evidence', '')}\n"
                        f"Flaw: {action['reason']}\n"
                        f"Line: {line['text']}\nReturn only the line.",
                        system_prompt="Senior anime recap narrator; "
                                      "never invent beyond evidence.")
                    candidate = fix_grammar(str(raw).strip()
                                            .splitlines()[0])
                    from core.explainer.script import evidence_issues
                    from core.explainer.script import (
                        _normalize_identity, grammar_issues)
                    candidate = fix_grammar(
                        _normalize_identity(candidate))
                    if len(candidate.split()) >= 6 and not [
                            i for i in evidence_issues(
                                candidate, line.get("evidence", ""))
                            if i.startswith("unsupported")] and \
                            not grammar_issues(candidate):
                        new = candidate
                except Exception:
                    pass
            if seg["role"] == "cliffhanger" and "?" not in new:
                new = new.rstrip(".") + ". What happens next?"
            if seg["role"] == "hook":
                new = hookify(new, line.get("evidence", ""))
            line["text"] = new
            line["words"] = len(new.split())
            log.append(f"beat {idx + 1}: line rewritten")
        elif kind == "shorten_line":
            words = line["text"].split()
            target = max(9, int(len(words) * 0.82))
            from core.explainer.script import _trim_words
            shortened = fix_grammar(_trim_words(line["text"],
                                                target))
            from core.explainer.script import grammar_issues as _gi
            if _gi(shortened):
                # Never trade pacing for a fragment: keep the
                # complete line and let speed carry the flaw.
                log.append(f"beat {idx + 1}: shorten rejected "
                           "(would break grammar)")
                continue
            line["text"] = shortened
            if seg["role"] in ("hook", "cliffhanger") and \
                    "?" not in line["text"]:
                line["text"] = line["text"].rstrip(".") + \
                    ". What happens next?"
            line["words"] = len(line["text"].split())
            log.append(f"beat {idx + 1}: line shortened to "
                       f"{line['words']} words (speed/pacing)")
        elif kind == "retrim_slice":
            shot = next((sh for sh in analysis.shots
                         if sh["id"] == seg["shot_id"]), None)
            if shot is not None:
                from core.explainer.script import _fit_slice
                fitted = _fit_slice(shot, float(seg["duration"]),
                                    analysis.duration)
                seg.update(fitted)
                log.append(f"beat {idx + 1}: slice retrimmed to "
                           "action onset")
        elif kind == "replace_beat":
            centre = (float(seg["in"]) + float(seg["out"])) / 2
            candidates = [sh for sh in analysis.shots
                          if sh["id"] not in used_shots
                          and 1.8 <= sh["duration"] <= 9.0
                          and float(sh.get("brightness", 0.5)) >= 0.08
                          and (sh.get("visual") or sh.get("dialogue"))]
            if not candidates and provider is not None and \
                    options.vision:
                # One fresh vision description for the best nearby
                # unused shot; bounded so CPU runs stay finite.
                pool = sorted(
                    (sh for sh in analysis.shots
                     if sh["id"] not in used_shots
                     and 1.8 <= sh["duration"] <= 9.0
                     and float(sh.get("brightness", 0.5)) >= 0.08),
                    key=lambda sh: -float(sh.get("importance", 0)))[:1]
                if pool:
                    probe_beat = {"index": idx, "role": seg["role"],
                                  "shot": pool[0]}
                    span = min(5.0, float(pool[0]["duration"]))
                    mid = (pool[0]["start"] + pool[0]["end"]) / 2
                    pool[0]["slice_in"] = round(mid - span / 2, 3)
                    pool[0]["slice_out"] = round(mid + span / 2, 3)
                    describe_beats(
                        analysis, [probe_beat], provider,
                        series=options.series, bible=bible,
                        vision_width=options.vision_width,
                        frames_per_beat=options.frames_per_beat,
                        progress=progress, cancel=cancel)
                    if pool[0].get("visual"):
                        candidates = pool
            if candidates:
                shot = max(candidates, key=lambda sh:
                           float(sh.get("importance", 0))
                           - abs((sh["start"] + sh["end"]) / 2
                                 - centre) / 240.0)
                used_shots.discard(seg["shot_id"])
                used_shots.add(shot["id"])
                beat = {"index": idx, "role": seg["role"],
                        "shot": shot}
                if beats is not None and idx < len(beats):
                    beats[idx] = beat
                new_lines = generate_narration(
                    [beat], max(6.0, float(seg["duration"])),
                    provider=provider, series=options.series,
                    bible=bible)
                lines[idx] = new_lines[0]
                from core.explainer.script import plan_segments as _ps
                new_seg = _ps([beat], new_lines,
                              float(seg["duration"]),
                              analysis.duration)[0]
                new_seg["beat"] = idx
                segments[idx] = new_seg
                log.append(f"beat {idx + 1}: replaced with "
                           f"{shot['id']} (evidence-backed)")
            else:
                log.append(f"beat {idx + 1}: no evidence-backed "
                           "replacement shot available; kept")
    return log


def _audit_and_score(outputs, segments, lines, analysis, options,
                     work, smap, progress):
    """Audit rendered output(s) and score against the rubric."""
    from core.explainer.quality import (audit_output,
                                        parse_ass_captions, score_plan)
    primary = outputs[0] if outputs else {}
    technical: Dict[str, Any] = {}
    caption_events = None
    if primary.get("path"):
        if progress:
            progress("quality", 0.995, "Auditing rendered output")
        technical = audit_output(
            primary["path"], segments,
            expected_duration=total_duration(segments),
            frame_dir=str(work / "quality_frames"))
        if primary.get("captions"):
            caption_events = parse_ass_captions(primary["captions"])
    transcript = None
    if options.quality == "publishable" and primary.get("path"):
        try:
            from core.explainer.analysis import transcribe_dialogue
            heard, _warning = transcribe_dialogue(
                primary["path"], model_size="tiny")
            transcript = [w for seg in heard
                          for w in str(seg.get("text", "")).split()]
        except Exception:
            transcript = None
    effective_target = options.target_seconds
    if options.consensus and segments:
        # Quality over duration: verified beats set the target.
        effective_target = min(options.target_seconds,
                               max(18.0, len(segments) * 5.8))
    beat_segments = segments
    if len(segments) != len(lines):
        beat_segments = []
        for beat_index, line in enumerate(lines):
            group = [seg for seg in segments
                     if seg.get("beat") == beat_index]
            if not group:
                continue
            beat_segments.append({
                **group[0],
                "in": group[0]["in"], "out": group[-1]["out"],
                "shot_start": group[0].get("shot_start",
                                           group[0]["in"]),
                "shot_end": group[0].get("shot_end",
                                         group[0]["out"]),
                "shot_spans": [round(g["out"] - g["in"], 3)
                               for g in group],
                "duration": sum(g["duration"] for g in group),
                "speed": sorted(g.get("speed", 1) for g in group)
                         [len(group) // 2],
                "motion": max(g.get("motion", 0) for g in group),
                "timeline_start": group[0].get("timeline_start", 0),
                "shots": len(group)})
    report = score_plan(
        beat_segments, lines, source_duration=analysis.duration,
        climax_time=smap.get("climax_time"),
        original_audio=options.original_audio,
        technical=technical, caption_events=caption_events,
        transcript_words=transcript,
        target_seconds=effective_target)
    # Independent judge: CLIP (different model family, seconds on
    # CPU) scores every rendered beat frame against its line.
    # The LLM vision judge is only a fallback when CLIP is absent;
    # asking the describing model to grade itself was v5's flaw.
    judgements = []
    verifier = _clip_verifier(options)
    if verifier is not None and verifier.available and \
            technical.get("beat_frames"):
        from core.explainer.clip_verify import score_line
        clip_beats = []
        from core.explainer.clip_verify import extract_frames as _ef
        for i, line in enumerate(lines):
            record = technical["beat_frames"][i] \
                if i < len(technical["beat_frames"]) else {}
            group = [seg for seg in segments
                     if seg.get("beat", i) == i] or \
                ([segments[i]] if i < len(segments) else [])
            frames = []
            for seg in group:
                frames += _ef(analysis.source,
                              float(seg.get("in", 0)),
                              float(seg.get("out", 0)),
                              work / "clip_audit",
                              f"beat{i}_{seg.get('shot_id', '')}",
                              fractions=(0.5,))
            frames = frames or [f["path"] for f in
                                record.get("frames", [])
                                if f.get("path")]
            scored = score_line(verifier, frames, line["text"])
            clip_beats.append({"beat": i, **scored})
            verdict = ("MATCH" if scored.get("passes") else
                       "PARTIAL" if (scored.get("mean") or 0) >= 0.20
                       else "MISMATCH")
            judgements.append({
                "beat": i, "verdict": verdict,
                "visible": f"CLIP line-frame mean "
                           f"{scored.get('mean')}, opening "
                           f"{scored.get('opening')}"})
        technical["clip_beats"] = clip_beats
        # Per-second sync curve: frame vs active caption line.
        if primary.get("path"):
            from core.explainer.clip_verify import extract_frames
            curve = []
            total = total_duration(segments)
            for sec in range(int(total)):
                seg_now = next(
                    (seg for seg in segments
                     if float(seg.get("timeline_start", 0)) <= sec
                     < float(seg.get("timeline_start", 0))
                     + float(seg.get("duration", 0))), None)
                if seg_now is None:
                    continue
                src_t = float(seg_now["in"]) + (
                    sec - float(seg_now.get("timeline_start", 0))) \
                    * float(seg_now.get("speed", 1.0))
                frames = extract_frames(
                    analysis.source, src_t, src_t + 0.9,
                    work / "clip_curve", f"s{sec}",
                    fractions=(0.5,))
                active = ""
                if seg_now is not None:
                    b = int(seg_now.get("beat", 0))
                    if b < len(lines):
                        active = lines[b]["text"]
                if frames and active:
                    scored = score_line(verifier, frames, active)
                    curve.append({"second": sec,
                                  "score": scored.get("mean"),
                                  "line": active})
            scores_only = [c["score"] for c in curve
                           if c["score"] is not None]
            technical["clip_curve"] = curve
            technical["clip_sync"] = {
                "min": min(scores_only) if scores_only else None,
                "avg": round(sum(scores_only) / len(scores_only), 4)
                if scores_only else None}
    if options.quality == "publishable" and technical.get(
            "beat_frames") and not judgements:
        try:
            from core.explainer.quality import judge_beat_frames
            provider = _provider(options)
            if options.judge_model:
                from dataclasses import replace as _replace
                provider = _provider(_replace(
                    options, model=options.judge_model))
            judgements = judge_beat_frames(
                provider, technical["beat_frames"], segments, lines,
                cache_path=str(work / "vision_judge_cache.json"))
        except Exception:
            judgements = []
    if options.quality == "publishable" and not judgements:
        judgements = [{"beat": None, "verdict": "MISMATCH",
                       "visible": "independent judge unavailable; "
                                  "publishable cannot be verified"}]
    if judgements:
        report = score_plan(
            beat_segments, lines, source_duration=analysis.duration,
            climax_time=smap.get("climax_time"),
            original_audio=options.original_audio,
            technical=technical, caption_events=caption_events,
            transcript_words=transcript,
            target_seconds=effective_target,
            vision_judgements=judgements)
        report.technical["vision_judgements"] = judgements
    return report



def _second_provider(options: ExplainerOptions):
    """Independent second vision provider for consensus (v5).

    Explicit --consensus-model wins; otherwise auto-detect a
    different installed Ollama vision model (cross-model consensus
    beats cross-prompt). Returns (provider, model_name, advice).
    """
    from core.explainer.consensus import model_advice
    available: List[str] = []
    if options.provider == "ollama":
        try:
            import urllib.request
            with urllib.request.urlopen(
                    "http://localhost:11434/api/tags",
                    timeout=3) as response:
                data = json.loads(response.read().decode())
            available = [str(m.get("name", ""))
                         for m in data.get("models", [])]
        except Exception:
            available = []
    advice = model_advice(available, current=options.model)
    wanted = options.consensus_model
    if not wanted and available:
        # Only a LARGER/different capable model is auto-used as
        # second opinion; a tiny model (moondream) answers checklist
        # sheets with garbage and would veto every beat. Same-model
        # second pass (different frames/prompt) is the fallback.
        for candidate in ("qwen2.5vl:7b", "llama3.2-vision"):
            if any(n.startswith(candidate) for n in available) \
                    and not options.model.startswith(candidate):
                wanted = candidate
                break
    if not wanted:
        return None, "", advice
    from dataclasses import replace as _replace
    return _provider(_replace(options, model=wanted)), wanted, advice


def _clip_verifier(options):
    if not options.clip_verify:
        return None
    try:
        from core.explainer.clip_verify import ClipVerifier
        from pathlib import Path as _P
        verifier = ClipVerifier(
            _P(options.clip_dir) if options.clip_dir else None)
        return verifier
    except Exception:
        return None


def _clip_verify_pool(analysis, pool, options, progress):
    """CLIP-verify every candidate; veto facts, score opening sync.

    For each candidate: extract start/mid/end frames of the exact
    slice, veto consensus facts CLIP disagrees with, record rich
    labels + frame drift, and try small slice-start shifts so the
    OPENING frame already shows the narrated subject. Candidates
    whose facts mostly veto or whose slice drifts internally are
    marked clip_pass=False and discarded by selection.
    """
    verifier = _clip_verifier(options)
    info: Dict[str, Any] = {"available": bool(
        verifier and verifier.available),
        "error": getattr(verifier, "error", "") if verifier else
        "disabled"}
    if not info["available"]:
        if options.quality == "publishable":
            analysis.warnings.append(
                "CLIP verification unavailable "
                f"({info['error']}); publishable cannot be "
                "independently verified.")
        return info
    from core.explainer.clip_verify import (NEGATIVE_LABELS,
                                            assess_labels, color_stats,
                                            extract_frames, frame_drift,
                                            top_rich_labels, verify_facts)
    from pathlib import Path as _P
    work = _P(data_dir()) / "explainer_work" / analysis.content_hash \
        / "clip_frames"
    for cand in pool:
        shot = cand["shot"]
        start = float(shot.get("slice_in", shot["start"]))
        end = float(shot.get("slice_out", shot["end"]))
        frames = extract_frames(analysis.source, start, end, work,
                                f"{shot['id']}_{start:.1f}")
        if len(frames) < 2:
            cand["clip_pass"] = False
            cand["clip"] = {"error": "frames unavailable"}
            continue
        consensus = cand.get("consensus", {})
        result = verify_facts(verifier, frames,
                              consensus.get("facts", {}))
        labels = top_rich_labels(verifier, frames)
        drift = frame_drift(verifier, frames)
        vetoed = result["vetoed"]
        if vetoed:
            consensus["facts"] = result["facts"]
            consensus["confidence"] = round(max(
                0.0, float(consensus.get("confidence", 0))
                - 0.12 * len(vetoed)), 3)
            consensus.setdefault("clip_vetoed", []).extend(vetoed)
        # Opening-frame sync: if the first frame's top label is
        # weak vs mid, try shifting the slice start inside the shot.
        opening_label_score = labels[0]["score"] if labels else 0
        best_start, best_score = start, opening_label_score
        span = end - start
        for shift in (-0.8, -0.4, 0.4, 0.8):
            new_start = start + shift
            if new_start < float(shot["start"]) or \
                    new_start + span > float(shot["end"]):
                continue
            trial = extract_frames(analysis.source, new_start,
                                   new_start + span, work,
                                   f"{shot['id']}_{new_start:.1f}",
                                   fractions=(0.03,))
            if not trial:
                continue
            trial_labels = top_rich_labels(verifier, trial, count=1)
            score = trial_labels[0]["score"] if trial_labels else 0
            if score > best_score + 0.01:
                best_start, best_score = new_start, score
        if best_start != start:
            shot["slice_in"] = round(best_start, 3)
            shot["slice_out"] = round(best_start + span, 3)
            frames = extract_frames(analysis.source, best_start,
                                    best_start + span, work,
                                    f"{shot['id']}_{best_start:.1f}")
            labels = top_rich_labels(verifier, frames)
            drift = frame_drift(verifier, frames)
        # v11 label competition: risky top label with weak margin
        # (or beaten by a negative decoy / colour prior) is
        # replaced by a safer generic subject before narration.
        neg_scores = verifier.label_scores(frames, NEGATIVE_LABELS)
        negatives = {k: sum(v) / len(v)
                     for k, v in neg_scores.items() if v}
        assessment = assess_labels(
            labels, negatives, color_stats(frames),
            consensus_conf=float(consensus.get('confidence', 0)))
        cand["label_assessment"] = assessment
        cand["clip_only_ok"] = bool(assessment["clip_only_ok"])
        safe_labels = [entry["label"] for entry in labels
                       if entry["score"] >= 0.20]
        if assessment["safe_label"] and safe_labels and \
                assessment["safe_label"] != safe_labels[0]:
            safe_labels = [assessment["safe_label"]] + \
                [l for l in safe_labels
                 if l != assessment["original_label"]]
        cand["clip_labels"] = safe_labels
        cand["clip"] = {
            "vetoed": vetoed, "scores": result["scores"],
            "top_labels": labels, "drift": drift,
            "opening_shift": round(best_start - start, 3),
        }
        shot["clip_score"] = round(
            (labels[0]["score"] if labels else 0)
            + (0.05 if drift is not None and drift >= 0.75 else 0)
            - 0.03 * len(vetoed), 4)
        cand["clip_pass"] = bool(
            len(vetoed) <= 1
            and (drift is None or drift >= 0.55)
            and (float(consensus.get("confidence", 0)) >= 0.35
                 or cand.get("clip_only_ok")))
    passed = sum(1 for c in pool if c.get("clip_pass"))
    info.update({"candidates": len(pool), "passed": passed,
                 "discarded": len(pool) - passed})
    if progress:
        progress("understand", 0.81,
                 f"CLIP verification: {passed}/{len(pool)} "
                 "candidates passed independent check")
    return info


def _clip_prefilter(analysis, pool, options, keep=24):
    """CLIP rich-label prefilter before expensive LLM consensus.

    Scores every candidate's mid frame cheaply (seconds total) and
    keeps the clearest, most concrete shots with window diversity,
    so a bigger pool survives on CPU.
    """
    verifier = _clip_verifier(options)
    if verifier is None or not verifier.available or len(pool) <= keep:
        return pool, {"prefiltered": False, "pool": len(pool)}
    from core.explainer.clip_verify import extract_frames, top_rich_labels
    from pathlib import Path as _P
    work = _P(data_dir()) / "explainer_work" / analysis.content_hash \
        / "clip_frames"
    for cand in pool:
        shot = cand["shot"]
        frames = extract_frames(
            analysis.source, float(shot.get("slice_in", shot["start"])),
            float(shot.get("slice_out", shot["end"])), work,
            f"pre_{shot['id']}", fractions=(0.5,))
        labels = top_rich_labels(verifier, frames, count=1)
        cand["prefilter_score"] = (
            (labels[0]["score"] if labels else 0.0)
            + 0.3 * float(shot.get("importance", 0))
            + 0.1 * float(shot.get("motion", 0)))
        cand["prefilter_label"] = labels[0]["label"] if labels else ""
    ranked = sorted(pool, key=lambda c: -c["prefilter_score"])
    chosen, windows = [], {}
    # Round-robin per story window: 1 per window, then 2nd, ...
    # Global ranking filled the pool with early-film shots and
    # the Sintel recap never showed the second half.
    for cap in (1, 2, 3, 4, 99):
        for cand in ranked:
            if cand in chosen:
                continue
            w = cand.get("window", 0)
            if windows.get(w, 0) >= cap:
                continue
            chosen.append(cand)
            windows[w] = windows.get(w, 0) + 1
            if len(chosen) >= keep:
                break
        if len(chosen) >= keep:
            break
    if len(chosen) < keep:
        for cand in ranked:
            if cand not in chosen:
                chosen.append(cand)
            if len(chosen) >= keep:
                break
    chosen.sort(key=lambda c: c["shot"]["start"])
    return chosen, {"prefiltered": True, "pool_before": len(pool),
                    "pool_after": len(chosen)}


def _event_graph_plan(analysis, options, provider, bible, progress,
                      cancel):
    """v8: shot-level narration over the event graph.

    v7's flaw: one beat line over 3-4 shots, keeping >=2 shots
    even when CLIP said the line did not match them. v8 unit of
    narration is ONE SHOT: each shot gets its own clause from its
    own consensus+CLIP facts, CLIP-verified against its own
    frames; failures are replaced from spares or dropped.
    """
    from core.explainer.events import (build_events,
                                       central_question,
                                       extract_subtitles)
    from core.explainer.shot_script import (chain_clauses,
                                            coverage_report,
                                            role_for_position,
                                            select_spine)
    pool = candidate_pool(analysis, 20, oversample=4)
    if not pool:
        raise ExplainerError("No usable scenes found in this video.")
    for cand in pool:  # short slices: one action, no drift
        shot = cand["shot"]
        span = min(2.6, float(shot["end"] - shot["start"]))
        centre = (float(shot["start"]) + float(shot["end"])) / 2.0
        shot["slice_in"] = round(max(float(shot["start"]),
                                     centre - span / 2.0), 3)
        shot["slice_out"] = round(min(float(shot["end"]),
                                      shot["slice_in"] + span), 3)
    pool, prefilter_info = _clip_prefilter(analysis, pool, options,
                                           keep=options.candidate_keep)
    second, second_model, advice = _second_provider(options)
    if advice.get("warning"):
        analysis.warnings.append(advice["warning"])
    described = describe_candidates_consensus(
        analysis, pool, provider, second_provider=second,
        series=options.series, bible=bible,
        vision_width=options.vision_width,
        progress=progress, cancel=cancel)
    clip_info = _clip_verify_pool(analysis, pool, options, progress)
    subtitles = extract_subtitles(analysis.source)
    if subtitles.get("note"):
        analysis.warnings.append("Subtitles: " + subtitles["note"])
    events = build_events(pool, dialogue=analysis.dialogue,
                          subtitles=subtitles.get("embedded", []))
    identity = bible[0].name if bible else "The hero"
    question = central_question(events, options.synopsis,
                                options.series)
    from core.explainer.shot_script import effective_story_end as _ese
    selected, spares = select_spine(
        events, options.target_seconds,
        _ese(analysis.shots, analysis.duration))
    if len(selected) < 8:
        raise ExplainerError(
            f"Shot-level verification kept only {len(selected)} "
            "shots; refusing to narrate unverified scenes.")
    # Per-shot clause CLIP verification; replace or drop failures.
    verifier = _clip_verifier(options)
    clip_checked = bool(verifier is not None and verifier.available)
    replaced = dropped = 0
    if clip_checked:
        from core.explainer.clip_verify import (extract_frames,
                                                score_line)
        from pathlib import Path as _P
        work = _P(data_dir()) / "explainer_work" \
            / analysis.content_hash / "clip_frames"

        def clause_ok(event, clause):
            frames = extract_frames(
                analysis.source, event["start"], event["end"],
                work, f"ev_{event['shot_id']}")
            result = score_line(verifier, frames, clause)
            event["clause_clip"] = result
            return (result.get("mean") or 0) >= 0.20 and \
                (result.get("opening") or 0) >= 0.185 and \
                (result.get("min") or 0) >= 0.17

        from core.explainer.shot_script import clause_for_event
        verified_sel = []
        for event in selected:
            if clause_ok(event, clause_for_event(event, identity)):
                verified_sel.append(event)
                continue
            spare = next((s for s in spares
                          if abs(s["start"] - event["start"])
                          < analysis.duration / 3
                          and clause_ok(
                              s, clause_for_event(s, identity))),
                         None)
            if spare is not None:
                spares.remove(spare)
                verified_sel.append(spare)
                replaced += 1
            else:
                dropped += 1
        selected = sorted(verified_sel, key=lambda e: e["start"])
        # v9 duration: reuse verified long shots with a DIFFERENT
        # non-overlapping slice (re-verified) instead of padding
        # with unverified footage or slow-motion.
        reused = 0
        if len(selected) < 12:
            import copy as _copy
            for event in list(selected):
                if len(selected) >= 22:
                    break
                span = event["end"] - event["start"]
                room_after = event["shot_end"] - event["end"]
                room_before = event["start"] - event["shot_start"]
                alt = None
                if room_after >= span:
                    alt = _copy.deepcopy(event)
                    alt["start"] = round(event["end"] + 0.1, 3)
                    alt["end"] = round(alt["start"] + span, 3)
                elif room_before >= span:
                    alt = _copy.deepcopy(event)
                    alt["end"] = round(event["start"] - 0.1, 3)
                    alt["start"] = round(alt["end"] - span, 3)
                if alt is not None and clause_ok(
                        alt, clause_for_event(alt, identity,
                                              variant=1)):
                    alt["id"] = event["id"] + "_b"
                    alt["reused_slice"] = True
                    selected.append(alt)
                    reused += 1
            selected.sort(key=lambda e: e["start"])
    if len(selected) < 8:
        raise ExplainerError(
            f"Clause verification kept only {len(selected)} shots; "
            "refusing to pad with mismatched footage.")
    # ---- v10 temporal pass: motion, alignment, verb checks ----
    # Root cause of v9 mismatch: clauses described a static frame
    # and played over seconds of motion, slice centred on the
    # shot before the clause existed. Now: classify what moves,
    # build the clause from the action, re-choose the slice
    # around where the named subject peaks, drop internal cuts /
    # reversals instead of narrating around them.
    temporal_info = {"enabled": bool(options.temporal),
                     "dropped": 0, "shots": []}
    motions = []
    if options.temporal:
        from core.explainer.temporal import (
            align_slice, motion_profile, temporal_clause,
            verify_clause_temporal)
        kept, kept_motions = [], []
        for event in selected:
            motion = motion_profile(analysis.source,
                                    event["start"], event["end"])
            clause = temporal_clause(event, motion, identity)
            # Word-visual alignment inside the shot bounds.
            if clip_checked:
                from core.explainer.clip_verify import extract_frames
                from pathlib import Path as _P2
                work2 = _P2(data_dir()) / "explainer_work" \
                    / analysis.content_hash / "clip_frames"
                # Align near the verified slice, never across the
                # whole shot: reused slices collapsed onto the
                # original slice (duplicate footage + clause).
                align_lo = max(event["shot_start"],
                               event["start"] - 1.0)
                align_hi = min(event["shot_end"],
                               event["end"] + 1.0)
                frames = extract_frames(
                    analysis.source, align_lo, align_hi, work2,
                    f"align_{event['shot_id']}",
                    fractions=tuple(i / 7 for i in range(8)))
                if frames:
                    sims = verifier.similarity(frames, [clause])
                    scores = [float(r[0]) for r in sims]
                    aligned = align_slice(
                        scores, align_lo, align_hi,
                        max(2.2, event["end"] - event["start"]))
                    event["start"], event["end"] = \
                        aligned["in"], aligned["out"]
                    event["alignment"] = aligned
                    motion = motion_profile(
                        analysis.source, event["start"],
                        event["end"])
                    clause = temporal_clause(event, motion, identity)
            trajectory = []
            if clip_checked:
                from core.explainer.clip_verify import (
                    extract_frames as _ef2, top_rich_labels)
                from pathlib import Path as _P3
                work3 = _P3(data_dir()) / "explainer_work" \
                    / analysis.content_hash / "clip_frames"
                tframes = _ef2(analysis.source, event["start"],
                               event["end"], work3,
                               f"traj_{event['shot_id']}",
                               fractions=(0.05, 0.3, 0.55, 0.8, 0.97))
                for fr in tframes:
                    top = top_rich_labels(verifier, [fr], count=1)
                    trajectory.append(top[0]["label"] if top else "")
            _assess = event.get("label_assessment") or {}
            claimed = (event["clip_labels"][0]
                       if event["clip_labels"] and _assess.get(
                           "reason", "margin_ok") == "margin_ok"
                       else "")
            check = verify_clause_temporal(
                clause, motion, trajectory, claimed)
            event["temporal"] = {"motion": motion,
                                 "clause": clause,
                                 "trajectory": trajectory,
                                 "check": check}
            temporal_info["shots"].append(
                {"event_id": event["id"],
                 "motion_class": motion["class"],
                 "mean_diff": motion["mean_diff"],
                 "trajectory": trajectory,
                 "alignment": event.get("alignment"),
                 "issues": check["issues"]})
            if any(min(event["end"], k["end"])
                   - max(event["start"], k["start"])
                   > 0.5 * min(event["end"] - event["start"],
                               k["end"] - k["start"])
                   for k in kept):
                temporal_info["dropped"] += 1
                temporal_info.setdefault(
                    "duplicate_slices", []).append(event["id"])
                continue
            hard = [i for i in check["issues"]
                    if i.startswith(("internal_cut",
                                     "action_reversal"))]
            if hard and len(selected) - temporal_info["dropped"] > 10:
                temporal_info["dropped"] += 1
                continue
            kept.append(event)
            kept_motions.append(motion)
        if len(kept) >= 8:
            selected, motions = kept, kept_motions
        else:
            motions = [e.get("temporal", {}).get("motion", {})
                       for e in selected]
    if options.temporal and options.temporal_vision and selected:
        # Ordered-frames vision (START -> CHANGE -> END). A row
        # the model calls a cut is dropped like a measured cut;
        # CHANGE text is recorded as evidence beside the clause.
        try:
            from core.explainer.temporal import (
                describe_temporal_vision)
            from pathlib import Path as _P4
            visions = describe_temporal_vision(
                provider, analysis.source, selected,
                _P4(data_dir()) / "explainer_work"
                / analysis.content_hash / "temporal")
            kept2, motions2 = [], []
            for event, vision, motion in zip(
                    selected, visions,
                    motions or [{}] * len(selected)):
                event.setdefault("temporal", {})["vision"] = vision
                if vision.get("moves", "").lower().startswith("cut") \
                        and len(selected) - temporal_info["dropped"] > 10:
                    temporal_info["dropped"] += 1
                    temporal_info.setdefault(
                        "vision_cuts", []).append(event["id"])
                    continue
                kept2.append(event)
                motions2.append(motion)
            if len(kept2) >= 8:
                selected, motions = kept2, motions2
            temporal_info["vision_described"] = sum(
                1 for v in visions if v.get("change"))
        except Exception as exc:  # vision is evidence, not a gate
            analysis.warnings.append(
                f"temporal vision failed: {str(exc)[:120]}")
    from core.explainer.shot_script import effective_story_end
    story_end = effective_story_end(analysis.shots,
                                    analysis.duration)
    coverage = coverage_report(selected, story_end)
    for warning in coverage["warnings"]:
        analysis.warnings.append("Coverage: " + warning)
    blockers = []
    if not analysis.dialogue and not options.synopsis.strip() \
            and not bible:
        blockers.append(
            "No dialogue, synopsis or character bible: story "
            "relation cannot be verified, publishable blocked. "
            "Add --synopsis or --characters.")
        analysis.warnings.append(blockers[-1])
    from core.explainer.eval import run_eval
    eval_result = run_eval()
    if not eval_result["ok"]:
        blockers.append(
            f"Training eval failing {eval_result['passed']}/"
            f"{eval_result['total']}; publishable blocked.")
        analysis.warnings.append(blockers[-1])
    if options.temporal and motions and len(motions) == len(selected):
        from core.explainer.temporal import chain_temporal_clauses
        temporal_clauses = chain_temporal_clauses(
            selected, motions, identity,
            question="Where does this lead?")
        v9_clauses = chain_clauses(selected, identity,
                                   question="Where does this lead?")
        # v11 best-of: v10 temporal clauses regressed Hero vs v9
        # (camera/subject confusion). Generate both styles per
        # shot, pick the higher VERIFIED score: CLIP line score
        # minus temporal-verb issues minus repetition. Neither
        # style wins by fiat again.
        clauses = []
        chosen_style = []
        if clip_checked:
            from core.explainer.clip_verify import (extract_frames
                                                    as _ef3, score_line)
            from core.explainer.temporal import verify_clause_temporal
            from pathlib import Path as _P5
            work5 = _P5(data_dir()) / "explainer_work" \
                / analysis.content_hash / "clip_frames"
            for event, motion, tc, vc in zip(
                    selected, motions, temporal_clauses, v9_clauses):
                frames = _ef3(analysis.source, event["start"],
                              event["end"], work5,
                              f"best_{event['shot_id']}")
                def _score(clause):
                    r = score_line(verifier, frames, clause)
                    issues = verify_clause_temporal(
                        clause, motion,
                        event.get("temporal", {}).get(
                            "trajectory", []),
                        event["clip_labels"][0]
                        if event["clip_labels"] else "")["issues"]
                    repeat = sum(1 for c in clauses
                                 if c[:28] == clause[:28])
                    return ((r.get("mean") or 0)
                            + 0.5 * (r.get("min") or 0)
                            - 0.10 * len(issues) - 0.05 * repeat)
                if _score(tc) >= _score(vc):
                    clauses.append(tc); chosen_style.append("temporal")
                else:
                    clauses.append(vc); chosen_style.append("v9")
            temporal_info["best_of"] = chosen_style
        else:
            clauses = temporal_clauses
    else:
        clauses = chain_clauses(selected, identity,
                                question="Where does this lead?")
    from core.explainer.shot_script import trim_clause_for_span
    clauses = [trim_clause_for_span(
        c, min(e["shot_end"] - e["start"],
               max(e["end"] - e["start"], 2.2)))
        for c, e in zip(clauses, selected)]
    lines, segments = [], []
    total = len(selected)
    for i, (event, text) in enumerate(zip(selected, clauses)):
        role = role_for_position(i, total)
        words = len(text.split())
        duration = round(max(2.2, min(4.2, words / 2.5 + 0.3)), 3)
        span = min(event["shot_end"] - event["start"],
                   max(event["end"] - event["start"], duration))
        # v10: never slow-motion below 0.85x to fit narration --
        # stretched speed changes the action being narrated.
        if span / duration < 0.85:
            duration = round(max(1.8, span / 0.85), 3)
        elif span / duration > 1.15:
            duration = round(span / 1.15, 3)
        from core.explainer.events import _subject_phrase
        lines.append({
            "text": text, "words": words,
            "evidence": (
                f"{event['id']} subject={_subject_phrase(event)} "
                f"action={event['action']} "
                f"setting={event['setting']} "
                f"labels={','.join(event['clip_labels'])} "
                f"conf={event['confidence']:.2f}"
                + (f" dialogue={event['dialogue']}"
                   if event["dialogue"] else "")),
            "characters": [bible[0].name] if bible else [],
            "quality_issues": [], "event_ids": [event["id"]],
            "role": role, "confidence": event["confidence"],
            "clip_labels": list(event["clip_labels"]),
            "clip_only_ok": bool(event.get("clip_only_ok")),
            "clause_clip": event.get("clause_clip"),
            "temporal": event.get("temporal"),
            "alignment": event.get("alignment"),
        })
        transition = ("zoomin" if i == 0 else
                      "fadeblack" if i == total - 1 else
                      "wipeleft" if role == "climax" else "fade")
        segments.append({
            "beat": i, "role": role,
            "shot_id": event["shot_id"], "event_id": event["id"],
            "in": round(event["start"], 3),
            "out": round(event["start"] + span, 3),
            "shot_start": event["shot_start"],
            "shot_end": event["shot_end"],
            "duration": duration,
            "speed": round(span / duration, 3),
            "motion": event["motion"],
            "brightness": event["brightness"],
            "importance": event["importance"],
            "crop_center_x": event["crop_center_x"],
            "crop_center_x_end": event["crop_center_x_end"],
            "transition": transition,
            "transition_seconds": 0.35 if transition != "fade"
                                  else 0.08,
            "narration_index": i, "narration": text,
            "beat_duration": duration,
            "confidence": event["confidence"],
        })
    cursor = 0.0
    for seg in segments:
        seg["timeline_start"] = round(cursor, 3)
        cursor += seg["duration"] - seg["transition_seconds"]
    grounding = {"beats": len(lines), "visual": len(lines),
                 "dialogue": sum(1 for e in events if e["dialogue"]),
                 "grounded": len(lines), "coverage": 1.0,
                 "shots": len(segments)}
    info = {"pool_size": len(pool), "described": described,
            "verified_beats": len(lines), "shots": len(segments),
            "words": sum(l["words"] for l in lines),
            "second_model": second_model or "(same model, second pass)",
            "model_advice": advice, "clip": clip_info,
            "prefilter": prefilter_info, "subtitles": subtitles,
            "shot_level": {"clauses": len(clauses),
                           "clip_checked": clip_checked,
                           "replaced": replaced, "dropped": dropped,
                           "reused_slices": reused if clip_checked else 0,
                           "coverage": coverage,
                           "central_question": question,
                           "eval": {"passed": eval_result["passed"],
                                    "total": eval_result["total"],
                                    "ok": eval_result["ok"]},
                           "publishable_blockers": blockers,
                           "temporal": temporal_info},
            "event_graph": {"central_question": question,
                            "events": events,
                            "events_total": len(events),
                            "events_verified": sum(
                                1 for e in events if e["verified"]),
                            "shots_used": len(segments),
                            "synopsis_used": bool(
                                options.synopsis.strip())},
            "effective_target_seconds": round(
                sum(s["duration"] for s in segments), 1)}
    if progress:
        progress("script", 0.8,
                 f"Shot-level: {len(segments)} verified shots, "
                 f"one clause each, question: {question}")
    beat_dicts = [{"index": i, "role": seg["role"],
                   "shot": {"id": seg["shot_id"]}}
                  for i, seg in enumerate(segments)]
    return lines, segments, beat_dicts, described, grounding, info



def _consensus_plan(analysis, options, provider, bible, progress,
                    cancel):
    """Consensus Engine v5 plan: pool -> verify -> select -> narrate.

    Narration is assembled deterministically from consensus facts
    only; ambiguous candidates are discarded. If too few beats
    verify, the recap gets shorter (quality over duration) and the
    report says so -- it never pads with invented beats.
    """
    from core.explainer.consensus import (
        closed_vocab_issues, narration_from_consensus,
        select_verified_beats)
    from core.explainer.understand import arc_role
    count = max(3, min(60, int(round(options.target_seconds / 6.0))))
    pool = candidate_pool(analysis, count, oversample=3)
    if not pool:
        raise ExplainerError("No usable scenes found in this video.")
    per_beat = max(3.2, min(4.0, options.target_seconds / count))  # v6: max 4s slice, no drift
    for cand in pool:
        shot = cand["shot"]
        span = min(per_beat, float(shot["end"] - shot["start"]))
        centre = (float(shot["start"]) + float(shot["end"])) / 2.0
        shot["slice_in"] = round(max(float(shot["start"]),
                                     centre - span / 2.0), 3)
        shot["slice_out"] = round(min(float(shot["end"]),
                                      shot["slice_in"] + span), 3)
    second, second_model, advice = _second_provider(options)
    if advice.get("warning"):
        analysis.warnings.append(advice["warning"])
    described = describe_candidates_consensus(
        analysis, pool, provider, second_provider=second,
        series=options.series, bible=bible,
        vision_width=options.vision_width,
        progress=progress, cancel=cancel)
    clip_info = _clip_verify_pool(analysis, pool, options, progress)
    smap = story_map(analysis)
    chosen = select_verified_beats(
        pool, count, analysis.duration,
        min_confidence=options.min_confidence,
        climax_time=smap.get("climax_time"),
        ending_time=smap.get("ending_time"))
    if len(chosen) < 3:
        raise ExplainerError(
            "Consensus vision verified only "
            f"{len(chosen)} beats at confidence >= "
            f"{options.min_confidence} from {len(pool)} candidates; "
            "refusing to narrate unverified scenes. Use a larger "
            "vision model (qwen2.5vl:7b on GPU) or lower "
            "--min-confidence explicitly. "
            + ("; ".join(analysis.warnings[-3:])
               if analysis.warnings else ""))
    identity = bible[0].name if bible else "The hero"
    beats, lines = [], []
    connectors = ("", "Then, ", "But then, ", "Meanwhile, ",
                  "After that, ", "And then, ")
    for i, cand in enumerate(chosen):
        shot = cand["shot"]
        consensus = cand["consensus"]
        role = arc_role(i, len(chosen))
        facts = consensus["facts"]
        shot["visual"] = (
            "Consensus: " + ", ".join(
                f"{k}={v}" for k, v in facts.items()
                if v != "unknown")
            + f" (confidence {consensus['confidence']})")
        beats.append({"index": i, "shot": shot, "role": role})
        shot_span = float(shot.get("slice_out", shot["end"])
                          - shot.get("slice_in", shot["start"]))
        text = narration_from_consensus(
            consensus, role=role, identity=identity, variant=i,
            max_words=int(max(10, min(16, shot_span * 2.8))),
            clip_labels=cand.get("clip_labels"))
        if 0 < i < len(chosen) - 1 and role not in ("hook",):
            connector = connectors[i % len(connectors)]
            if connector and not text.startswith(connector):
                text = connector + text[:1].lower() + text[1:]
        issues = closed_vocab_issues(text, consensus)
        lines.append({
            "text": text, "words": len(text.split()),
            "evidence": shot["visual"] + " CLIP: "
                        + ", ".join(cand.get("clip_labels", [])),
            "characters": [bible[0].name] if bible else [],
            "quality_issues": issues,
            "consensus": consensus,
            "confidence": consensus["confidence"],
            "clip": cand.get("clip"),
            "clip_labels": cand.get("clip_labels", []),
        })
    # Quality over duration: target follows verified beats.
    effective_target = min(options.target_seconds,
                           max(18.0, len(chosen) * 5.8))
    segments = plan_segments(beats, lines, effective_target,
                             analysis.duration)
    for seg, cand in zip(segments, chosen):
        seg["confidence"] = cand["consensus"]["confidence"]
        seg["consensus"] = cand["consensus"]
        seg["clip"] = cand.get("clip")
    grounding = {"beats": len(chosen), "visual": len(chosen),
                 "dialogue": sum(1 for b in beats
                                 if b["shot"].get("dialogue")),
                 "grounded": len(chosen), "coverage": 1.0}
    info = {
        "pool_size": len(pool), "described": described,
        "verified_beats": len(chosen),
        "discarded": len(pool) - len(chosen),
        "min_confidence": options.min_confidence,
        "avg_confidence": round(sum(
            c["consensus"]["confidence"] for c in chosen)
            / len(chosen), 3),
        "second_model": second_model or "(same model, second pass)",
        "model_advice": advice,
        "clip": clip_info,
        "effective_target_seconds": effective_target,
        "candidates": [{
            "shot_id": c["shot"]["id"],
            "start": c["shot"]["start"], "end": c["shot"]["end"],
            "confidence": c["consensus"]["confidence"],
            "facts": c["consensus"]["facts"],
            "disagreements": c["consensus"]["disagreements"],
            "selected": c in chosen,
            "clip_pass": c.get("clip_pass"),
            "clip_labels": c.get("clip_labels", []),
            "clip_vetoed": (c.get("clip") or {}).get("vetoed", []),
            "clip_drift": (c.get("clip") or {}).get("drift"),
        } for c in pool],
    }
    if progress:
        progress("script", 0.8,
                 f"Consensus: {len(chosen)}/{len(pool)} candidates "
                 f"verified (avg confidence "
                 f"{info['avg_confidence']})")
    return lines, segments, beats, described, grounding, info



def explain_video(source: str, output_dir: str,
                  options: Optional[ExplainerOptions] = None,
                  progress: Progress = None,
                  cancel: Optional[threading.Event] = None,
                  provider_override=None) -> ExplainerResult:
    """Run the full explainer pipeline. See module docstring."""
    options = options or ExplainerOptions()
    started = time.time()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(source).stem

    analysis = analyze_video(
        source, transcribe=options.transcribe,
        whisper_model=options.whisper_model, language=options.language,
        use_cache=options.use_cache, progress=progress, cancel=cancel)
    check_cancel(cancel)
    work = Path(data_dir()) / "explainer_work" / analysis.content_hash
    work.mkdir(parents=True, exist_ok=True)

    bible = parse_character_bible(options.characters)
    normalize_dialogue_names(analysis, bible)
    score_shots(analysis)
    attach_characters(analysis, bible)
    if options.provider == "ollama":
        # Bound local generation: vision batches + one script call need
        # far fewer than the provider's 384-token default, and every
        # token is seconds on CPU.
        os.environ.setdefault("OLLAMA_NUM_PREDICT", "256")
    provider = provider_override if provider_override is not None \
        else _provider(options)

    plan_path = work / "plan.json"
    plan_key = hashlib.sha256(json.dumps({
        "target": options.target_seconds, "series": options.series,
        "characters": options.characters, "provider": options.provider,
        "model": options.model, "vision": options.vision,
        "engine_version": 40,  # v13 multi-shot script-first + craft
        "mode": options.mode,
        "synopsis": options.synopsis,
        "event_graph": options.event_graph,
        "consensus": options.consensus,
        "consensus_model": options.consensus_model,
        "min_confidence": options.min_confidence,
        "quality": options.quality,
        "require_vision": options.require_vision,
        "allow_ungrounded": options.allow_ungrounded,
        "clip_verify": options.clip_verify,
        "temporal": options.temporal,
        "temporal_vision": options.temporal_vision,
        "candidate_keep": options.candidate_keep,
    }, sort_keys=True).encode()).hexdigest()[:16]
    beats = lines = segments = None
    vision_described = 0
    consensus_info: Dict[str, Any] = {}
    if options.resume_script and plan_path.is_file():
        try:
            saved = json.loads(plan_path.read_text(encoding="utf-8"))
            if saved.get("key") == plan_key:
                lines, segments = saved["lines"], saved["segments"]
                vision_described = saved.get("vision_described", 0)
                consensus_info = saved.get("consensus", {})
                if progress:
                    progress("script", 0.8, "Resumed script checkpoint")
        except (ValueError, KeyError, OSError):
            lines = segments = None
    grounding: Dict[str, Any] = {}
    human_approved = False
    if options.approved_plan:
        from core.explainer.review import apply_review, load_review
        lines, segments = apply_review(load_review(options.approved_plan))
        human_approved = True
        vision_described = len(lines)
        grounding = {"beats": len(lines), "visual": len(lines),
                     "dialogue": len(analysis.dialogue),
                     "grounded": len(lines), "coverage": 1.0,
                     "shots": len(segments)}
    script_first_info: Dict[str, Any] = {}
    if lines is None and options.mode == "script-first":
        from core.explainer.script_first import (script_first_plan,
                                                story_inputs)
        inputs = story_inputs(analysis.dialogue, options.synopsis,
                              options.characters)
        if not inputs["has_story"]:
            if options.quality == "publishable":
                raise ExplainerError(
                    "Publishable script-first recap needs story "
                    "inputs: this video has no usable dialogue and "
                    "no synopsis was given. Add --synopsis and "
                    "--characters (character bible), or use a "
                    "video with dialogue/subtitles. Shot-first "
                    "draft mode describes visuals, not plot, and "
                    "is never publishable.")
            if progress:
                progress("script", 0.5,
                         "No synopsis/dialogue: falling back to "
                         "shot-first DRAFT (describes visuals, "
                         "not plot; add --synopsis for story)")
            script_first_info = {"mode": "shot-first-draft",
                                 "fallback_reason":
                                 "no story inputs", **inputs}
        else:
            try:
                lines, segments, grounding, script_first_info = \
                    script_first_plan(
                        analysis, options, provider, bible,
                        _clip_verifier(options), progress=progress,
                        cancel=cancel)
                vision_described = len(lines)
                plan_path.write_text(json.dumps(
                    {"key": plan_key, "lines": lines,
                     "segments": segments,
                     "vision_described": vision_described,
                     "consensus": {"script_first":
                                   script_first_info}}, indent=2),
                    encoding="utf-8")
            except ValueError as exc:
                if options.quality == "publishable":
                    raise ExplainerError(str(exc))
                if progress:
                    progress("script", 0.5,
                             f"Script-first unavailable ({exc}); "
                             "shot-first DRAFT fallback")
                script_first_info = {"mode": "shot-first-draft",
                                     "fallback_reason": str(exc)}
                lines = segments = None
    if lines is None and options.consensus and options.vision \
            and provider is not None:
        plan_fn = _event_graph_plan if options.event_graph \
            else _consensus_plan
        lines, segments, beats, vision_described, grounding, \
            consensus_info = plan_fn(
                analysis, options, provider, bible, progress, cancel)
        plan_path.write_text(json.dumps(
            {"key": plan_key, "lines": lines, "segments": segments,
             "vision_described": vision_described,
             "consensus": consensus_info}, indent=2),
            encoding="utf-8")
    if lines is None:
        # Beats first, then vision on exactly those shots: sampling
        # keyframes independently left most beats with no evidence.
        beats = select_beats(analysis, options.target_seconds)
        if not beats:
            raise ExplainerError("No usable scenes found in this video.")
        # Provisional slice per beat so vision describes the exact
        # footage that will play under the narration, not a whole
        # long shot the slice later drifts away from.
        per_beat = max(3.2, min(5.8,
                                options.target_seconds / len(beats)))
        for beat in beats:
            shot = beat["shot"]
            span = min(per_beat, float(shot["end"] - shot["start"]))
            centre = (float(shot["start"]) + float(shot["end"])) / 2.0
            shot["slice_in"] = round(max(float(shot["start"]),
                                         centre - span / 2.0), 3)
            shot["slice_out"] = round(min(float(shot["end"]),
                                          shot["slice_in"] + span), 3)
        if options.vision and provider is not None:
            vision_described = describe_beats(
                analysis, beats, provider, series=options.series,
                bible=bible, vision_width=options.vision_width,
                frames_per_beat=options.frames_per_beat,
                montage=options.vision_montage,
                progress=progress, cancel=cancel)
        grounding = beat_grounding(beats)
        if (options.require_vision and not options.allow_ungrounded
                and grounding["coverage"] < 0.8):
            raise ExplainerError(
                "Narration would be ungrounded: only "
                f"{grounding['grounded']}/{grounding['beats']} beats "
                "have vision or dialogue evidence "
                f"(vision described {vision_described}, dialogue "
                f"segments {len(analysis.dialogue)}). Refusing to "
                "invent a story over the picture. Check the vision "
                "provider/model is running, or pass "
                "--allow-ungrounded to override explicitly. "
                + ("; ".join(analysis.warnings[-3:])
                   if analysis.warnings else ""))
        if progress:
            progress("script", 0.8,
                     f"Writing {len(beats)}-beat explainer script")
        lines = generate_narration(beats, options.target_seconds,
                                   provider=provider, series=options.series,
                                   bible=bible)
        segments = plan_segments(beats, lines, options.target_seconds,
                                 analysis.duration)
        plan_path.write_text(json.dumps(
            {"key": plan_key, "lines": lines, "segments": segments,
             "vision_described": vision_described}, indent=2),
            encoding="utf-8")
    check_cancel(cancel)

    if len(segments) == len(lines) and lines:
        from core.explainer.shot_script import trim_to_target
        lines, segments = trim_to_target(
            lines, segments, options.target_seconds)
    from core.explainer.tiers import quality_tier, recommend
    tier = quality_tier(options.provider, options.model)
    if options.plan_only and not human_approved:
        from core.explainer.review import build_review, save_review
        used = {seg.get("event_id") for seg in segments}
        alternatives = [e for e in consensus_info.get(
            "event_graph", {}).get("events", [])
            if e.get("verified") and e["id"] not in used]
        review = build_review(source, lines, segments, alternatives,
                              work, tier)
        review_path = save_review(review, out_dir / "review.json")
        return ExplainerResult(
            source=source, outputs=[], project_path="",
            report_path=str(review_path),
            report={"plan_only": True, "review": str(review_path),
                    "tier": tier, "recommendation": recommend(),
                    "shots": len(segments),
                    "script": [l["text"] for l in lines]})
    title = (f"{options.series} — Episode Explained" if options.series
             else "Episode Explained")
    smap = story_map(analysis)
    # Quality Engine v4 self-review loop: render -> audit the actual
    # output -> repair -> re-render. Publishable mode iterates until
    # the rubric gates pass, rounds run out, or a round stops
    # improving. The claim in the report follows the gates, always.
    rounds = (max(0, options.max_repair_rounds)
              if options.quality == "publishable" else 0)
    quality_history: List[Dict[str, Any]] = []
    outputs: List[Dict[str, Any]] = []
    narration_files: List[Path] = []
    quality_report = None
    previous_overall: Optional[float] = None
    for round_index in range(rounds + 1):
        check_cancel(cancel)
        narration_files = _synthesize(lines, work, options, progress,
                                      cancel)
        if len(segments) != len(lines):
            # Multi-shot beats: scale shots inside each beat to the
            # measured narration + pause; cuts stay on phrases.
            for beat_index, line in enumerate(lines):
                group = [seg for seg in segments
                         if seg.get("beat") == beat_index]
                if not group:
                    continue
                desired = float(line["narration_seconds"]) + float(
                    (line.get("performance") or {}).get(
                        "pause_after", 0.5))
                current = sum(seg["duration"] for seg in group)
                for seg in group:
                    seg["duration"] = round(
                        seg["duration"] * desired / current, 3)
                    # v13: trim/extend the source span with the
                    # duration so speed stays ~1.0x instead of
                    # fast-motion when TTS is quicker than plan.
                    span = seg["out"] - seg["in"]
                    want = seg["duration"]
                    lo = float(seg.get("shot_start", seg["in"]))
                    hi = float(seg.get("shot_end", seg["out"]))
                    centre = (seg["in"] + seg["out"]) / 2.0
                    new_span = max(0.4, min(hi - lo, want))
                    seg["in"] = round(max(
                        lo, min(centre - new_span / 2.0,
                                hi - new_span)), 3)
                    seg["out"] = round(seg["in"] + new_span, 3)
                    seg["speed"] = round(
                        (seg["out"] - seg["in"]) / seg["duration"], 3)
                group[0]["beat_duration"] = round(desired, 3)
                group[0]["narration"] = line["text"]
                group[0]["narration_seconds"] = \
                    line["narration_seconds"]
            cursor = 0.0
            for seg in segments:
                seg["timeline_start"] = round(cursor, 3)
                cursor += seg["duration"] - float(
                    seg.get("transition_seconds", 0.35))
        else:
            segments = refit_segments(
                segments, [line["narration_seconds"] for line in lines],
                analysis.duration)
            for seg, line in zip(segments, lines):
                seg["narration"] = line["text"]
                seg["narration_seconds"] = line["narration_seconds"]
        outputs = []
        for aspect in options.aspects:
            check_cancel(cancel)
            suffix = aspect.replace(":", "x")
            output = out_dir / f"{stem}-explainer-{suffix}.mp4"
            outputs.append(render_explainer(
                source, segments, narration_files, str(output),
                aspect=aspect, title=title,
                original_audio=options.original_audio,
                bgm=options.bgm, vertical_mode=options.vertical_mode,
                has_audio=bool(analysis.probe.get("has_audio")),
                work_dir=work, progress=progress, cancel=cancel))
        quality_report = _audit_and_score(
            outputs, segments, lines, analysis, options, work, smap,
            progress)
        entry = {"round": round_index,
                 "overall": quality_report.overall,
                 "publishable": quality_report.publishable,
                 "scores": quality_report.to_dict()["scores"],
                 "critical": len(quality_report.critical),
                 "flaws": [f.to_dict()
                           for f in quality_report.flaws],
                 "repairs_applied": []}
        quality_history.append(entry)
        (work / f"quality_round_{round_index}.json").write_text(
            json.dumps(entry, indent=2), encoding="utf-8")
        if progress:
            progress("quality", 0.996,
                     f"Round {round_index}: "
                     f"{quality_report.overall:.2f}/10 "
                     f"({'publishable' if quality_report.publishable else 'not publishable'})")
        if quality_report.publishable or round_index >= rounds:
            break
        if previous_overall is not None and \
                quality_report.overall <= previous_overall + 0.05:
            entry["stopped"] = "no improvement over previous round"
            break
        previous_overall = quality_report.overall
        from core.explainer.quality import plan_repairs
        actions = plan_repairs(quality_report)
        if not actions:
            entry["stopped"] = "no auto-repairable flaws remain"
            break
        entry["repairs_applied"] = _apply_repairs(
            actions, beats=beats, lines=lines, segments=segments,
            analysis=analysis, provider=provider, options=options,
            bible=bible, progress=progress, cancel=cancel)
        (work / f"quality_round_{round_index}.json").write_text(
            json.dumps(entry, indent=2), encoding="utf-8")

    project_path = out_dir / f"{stem}-explainer-project.json"
    _save_project(source, segments, lines, narration_files, options,
                  project_path, analysis)
    packaging = {}
    try:
        from core.explainer.packaging import write_packaging
        _q = (consensus_info.get("shot_level", {})
              .get("central_question", ""))
        if not _q and lines:
            _qs = [l["text"] for l in lines if "?" in l["text"]]
            _q = _qs[-1] if _qs else lines[0]["text"]
        packaging = write_packaging(
            source, out_dir, options.series, _q, lines, segments,
            total_duration(segments))
    except Exception as _exc:
        packaging = {"ok": False, "error": str(_exc)}
    if not script_first_info:
        script_first_info = consensus_info.get("script_first", {}) \
            if isinstance(consensus_info, dict) else {}
    if human_approved and lines and \
            lines[0].get("alignment_score") is not None:
        script_first_info = {"mode": "script-first",
                             "human_approved": True}
    report = {
        "mode": script_first_info.get(
            "mode", "shot-first-draft"
            if options.mode == "script-first" else options.mode),
        "script_first": script_first_info,
        "packaging": packaging,
        "tier": tier, "recommendation": recommend(),
        "human_approved": human_approved,
        "source": source, "series": options.series,
        "target_seconds": options.target_seconds,
        "probe": analysis.probe,
        "analysis_from_cache": analysis.from_cache,
        "shots_found": len(analysis.shots),
        "unique_keyframes": sum(1 for s in analysis.shots
                                if s.get("keyframe_unique")),
        "dialogue_segments": len(analysis.dialogue),
        "vision_described": vision_described,
        "grounding": grounding,
        "warnings": analysis.warnings,
        "audio_map": {k: analysis.audio_map.get(k)
                      for k in ("mean_db", "max_db", "silences")},
        "arc": story_arc([{"shot": next(
            s for s in analysis.shots if s["id"] == seg["shot_id"])}
            for seg in segments]),
        "beats": [{
            "beat": i, "role": line.get("role", ""),
            "event_ids": line.get("event_ids", []),
            "shots": [{
                "shot_id": seg["shot_id"],
                "event_id": seg.get("event_id"),
                "source_in": seg["in"], "source_out": seg["out"],
                "speed": seg["speed"], "duration": seg["duration"],
                "timeline_start": seg.get("timeline_start"),
                "transition": seg["transition"],
            } for seg in segments if seg.get("beat", i) == i],
            "narration": line["text"], "words": line["words"],
            "narration_seconds": line.get("narration_seconds"),
            "evidence": line["evidence"],
            "consensus": line.get("consensus"),
            "confidence": line.get("confidence"),
            "clip": line.get("clip"),
            "clip_labels": line.get("clip_labels", []),
            "wpm": line.get("wpm"),
            "quality_issues": line["quality_issues"],
        } for i, line in enumerate(lines)],
        "story_map": smap,
        "consensus": consensus_info,
        "quality": {
            "mode": options.quality,
            "max_repair_rounds": options.max_repair_rounds,
            "final": quality_report.to_dict()
            if quality_report else None,
            # Draft tier can never claim publishable without a
            # human approving the script (v9 honesty gate).
            "publishable": bool(quality_report
                                and quality_report.publishable
                                and (tier["tier"] != "draft"
                                     or human_approved)
                                # Shot-first describes visuals,
                                # not plot: never publishable (v12).
                                and script_first_info.get("mode")
                                == "script-first"),
            "iterations": quality_history,
        },
        "outputs": outputs,
        "project": str(project_path),
        "final_duration": total_duration(segments),
        "elapsed_seconds": round(time.time() - started, 2),
    }
    report_path = out_dir / f"{stem}-explainer-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if progress:
        progress("done", 1.0,
                 f"Explainer ready: {report['final_duration']:.1f}s, "
                 f"{len(outputs)} output(s)")
    return ExplainerResult(source=source, outputs=outputs,
                           project_path=str(project_path),
                           report_path=str(report_path), report=report)
