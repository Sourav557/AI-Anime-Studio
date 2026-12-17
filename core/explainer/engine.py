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
        key = hashlib.sha256(
            f"{options.tts_provider}|{voice}|{line['text']}".encode()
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
                await engine.synthesize(
                    apply_pronunciation(lines[index]["text"]),
                    str(paths[index]), voice=voice,
                    rate="-10%", pitch="+0Hz", style="documentary")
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
    for i, (seg, line) in enumerate(zip(segments, lines)):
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
            narration=line["text"], word_budget=line["words"],
            audio=Audio(file=str(narration_files[i]),
                        duration=line.get("narration_seconds")),
            characters=line["characters"],
            source_label=f"beat {i + 1} ({seg['role']})",
            source_path=source))
        timeline.add(TimelineClip(
            source, cursor, seg["duration"], in_point=seg["in"], track=0,
            name=f"Scene {i + 1} {seg['role']}", media_type="video",
            role="video", speed=seg["speed"],
            duck=options.original_audio == "duck", duck_level=0.05,
            volume=0.0 if options.original_audio == "mute" else 1.0))
        timeline.add(TimelineClip(
            str(narration_files[i]), cursor,
            float(line.get("narration_seconds") or seg["duration"]),
            track=2, name=f"Narration {i + 1}", media_type="audio",
            role="audio", audio_bus="dialogue"))
        timeline.add(TimelineClip(
            "", cursor, seg["duration"], track=3, name="Caption",
            media_type="caption", role="caption", text=line["text"]))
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
        line, seg = lines[idx], segments[idx]
        if kind == "rewrite_hook":
            line["text"] = hookify(line["text"], line.get("evidence", ""))
            line["words"] = len(line["text"].split())
            log.append(f"beat {idx + 1}: hook rewritten with stakes")
        elif kind == "rewrite_line":
            new = fix_grammar(line["text"])
            if provider is not None:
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
    report = score_plan(
        segments, lines, source_duration=analysis.duration,
        climax_time=smap.get("climax_time"),
        original_audio=options.original_audio,
        technical=technical, caption_events=caption_events,
        transcript_words=transcript,
        target_seconds=effective_target)
    # Vision judge runs when the deterministic gates are close to
    # passing: it is the only check that can catch a hallucinated
    # description, and publishable must not be claimed without it.
    if options.quality == "publishable" and technical.get(
            "beat_frames"):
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
        if not judgements:
            judgements = [{"beat": None, "verdict": "MISMATCH",
                           "visible": "vision judge unavailable; "
                                      "publishable cannot be "
                                      "verified"}]
        if judgements:
            report = score_plan(
                segments, lines, source_duration=analysis.duration,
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
    per_beat = max(3.2, min(5.8, options.target_seconds / count))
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
        shot_span = float(shot["end"] - shot["start"])
        text = narration_from_consensus(
            consensus, role=role, identity=identity, variant=i,
            max_words=int(max(8, min(13, shot_span * 2.4))))
        if 0 < i < len(chosen) - 1 and role not in ("hook",):
            connector = connectors[i % len(connectors)]
            if connector and not text.startswith(connector):
                text = connector + text[:1].lower() + text[1:]
        issues = closed_vocab_issues(text, consensus)
        lines.append({
            "text": text, "words": len(text.split()),
            "evidence": shot["visual"],
            "characters": [bible[0].name] if bible else [],
            "quality_issues": issues,
            "consensus": consensus,
            "confidence": consensus["confidence"],
        })
    # Quality over duration: target follows verified beats.
    effective_target = min(options.target_seconds,
                           max(18.0, len(chosen) * 5.8))
    segments = plan_segments(beats, lines, effective_target,
                             analysis.duration)
    for seg, cand in zip(segments, chosen):
        seg["confidence"] = cand["consensus"]["confidence"]
        seg["consensus"] = cand["consensus"]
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
        "effective_target_seconds": effective_target,
        "candidates": [{
            "shot_id": c["shot"]["id"],
            "start": c["shot"]["start"], "end": c["shot"]["end"],
            "confidence": c["consensus"]["confidence"],
            "facts": c["consensus"]["facts"],
            "disagreements": c["consensus"]["disagreements"],
            "selected": c in chosen,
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
        "engine_version": 18,
        "consensus": options.consensus,
        "consensus_model": options.consensus_model,
        "min_confidence": options.min_confidence,
        "quality": options.quality,
        "require_vision": options.require_vision,
        "allow_ungrounded": options.allow_ungrounded,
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
    if lines is None and options.consensus and options.vision \
            and provider is not None:
        lines, segments, beats, vision_described, grounding, \
            consensus_info = _consensus_plan(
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
    report = {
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
            "beat": seg["beat"], "role": seg["role"],
            "shot_id": seg["shot_id"],
            "source_in": seg["in"], "source_out": seg["out"],
            "speed": seg["speed"], "duration": seg["duration"],
            "timeline_start": seg.get("timeline_start"),
            "transition": seg["transition"],
            "narration": line["text"], "words": line["words"],
            "narration_seconds": line.get("narration_seconds"),
            "evidence": line["evidence"],
            "consensus": line.get("consensus"),
            "confidence": line.get("confidence"),
            "wpm": line.get("wpm"),
            "quality_issues": line["quality_issues"],
        } for seg, line in zip(segments, lines)],
        "story_map": smap,
        "consensus": consensus_info,
        "quality": {
            "mode": options.quality,
            "max_repair_rounds": options.max_repair_rounds,
            "final": quality_report.to_dict()
            if quality_report else None,
            "publishable": bool(quality_report
                                and quality_report.publishable),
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
