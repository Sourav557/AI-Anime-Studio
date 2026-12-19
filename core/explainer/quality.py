"""Quality Engine v4: measurable rubric, output audit, repair planning.

Honesty contract: this module never guarantees a 10/10 or a publishable
video. It scores what can be measured deterministically (sync evidence,
grammar, pacing, captions, loudness, black/freeze/silence, coverage,
arc, hook, crop, original-audio mode) and the engine may only claim
"publishable" when the weighted score clears the threshold AND no
critical flaw remains. Vision-model correctness (does the description
itself match the pixels?) cannot be proven by these checks; a weak
vision model caps the achievable score no matter how clean the gates are.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from core.explainer.script import (check_explainer_lines, evidence_issues,
                                   grammar_issues, line_similarity)
from core.ffmpeg_utils import tool_path

PUBLISHABLE_THRESHOLD = 8.5
DIMENSION_FLOOR = 8.0
WEIGHTS = {
    "sync": 0.22, "story": 0.16, "narration": 0.14, "voice": 0.08,
    "audio": 0.10, "captions": 0.10, "editing": 0.10, "technical": 0.10,
}
SEVERITY_PENALTY = {"critical": 2.2, "major": 1.0, "minor": 0.35}

_STATIONARY = {"stationary", "still", "standing", "stands", "sitting",
               "sits", "waiting", "waits", "motionless", "frozen"}
_FAST = {"running", "runs", "flying", "flies", "chasing", "fighting",
         "falling", "jumping", "racing", "charging", "escaping"}
_STAKES = {"why", "what", "who", "how", "secret", "never", "only",
           "last", "first", "danger", "trap", "betray", "die", "death",
           "kill", "save", "lose", "lost", "truth", "mysterious",
           "impossible", "before", "too late", "everyone", "nobody"}
_IDENTITY_LABELS = ["the hero", "hero", "the man", "a man", "the woman",
                    "the figure", "the lone figure", "the protagonist",
                    "the boy", "the girl"]
_CAUSAL = ("but ", "because", "so ", "then", "meanwhile", "until",
           "after", "before", "when", "yet ", "however")


@dataclass
class Flaw:
    dimension: str
    severity: str            # critical | major | minor
    code: str
    message: str
    beat: Optional[int] = None
    repair: str = ""         # repair action type, "" = not auto-repairable

    def to_dict(self) -> Dict[str, Any]:
        return {"dimension": self.dimension, "severity": self.severity,
                "code": self.code, "message": self.message,
                "beat": self.beat, "repair": self.repair}


@dataclass
class QualityReport:
    scores: Dict[str, float] = field(default_factory=dict)
    flaws: List[Flaw] = field(default_factory=list)
    technical: Dict[str, Any] = field(default_factory=dict)

    @property
    def overall(self) -> float:
        return round(sum(self.scores.get(d, 0.0) * w
                         for d, w in WEIGHTS.items()), 2)

    @property
    def critical(self) -> List[Flaw]:
        return [f for f in self.flaws if f.severity == "critical"]

    @property
    def publishable(self) -> bool:
        majors = sum(1 for f in self.flaws if f.severity == "major")
        return (self.overall >= PUBLISHABLE_THRESHOLD
                and not self.critical
                and majors <= 1
                and all(self.scores.get(d, 0.0) >= DIMENSION_FLOOR
                        for d in WEIGHTS))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall": self.overall,
            "publishable": self.publishable,
            "threshold": PUBLISHABLE_THRESHOLD,
            "dimension_floor": DIMENSION_FLOOR,
            "weights": WEIGHTS,
            "scores": {d: round(self.scores.get(d, 0.0), 2)
                       for d in WEIGHTS},
            "critical_count": len(self.critical),
            "flaws": [f.to_dict() for f in self.flaws],
            "technical": self.technical,
            "honesty": ("Publishable is claimed only when overall >= "
                        f"{PUBLISHABLE_THRESHOLD}, every dimension >= "
                        f"{DIMENSION_FLOOR}, zero critical flaws "
                        "and at most one major flaw. "
                        "No score here guarantees YouTube success; "
                        "vision-model accuracy is not provable by "
                        "deterministic checks."),
        }

    def summary(self) -> str:
        dims = " ".join(f"{d} {self.scores.get(d, 0):.1f}"
                        for d in WEIGHTS)
        verdict = ("PUBLISHABLE (gates pass)" if self.publishable
                   else "NOT publishable")
        lines = [f"Quality {self.overall:.2f}/10 — {verdict}",
                 f"  {dims}"]
        for flaw in self.flaws[:12]:
            where = f" beat {flaw.beat + 1}" if flaw.beat is not None else ""
            lines.append(f"  [{flaw.severity}] {flaw.dimension}{where}: "
                         f"{flaw.message}")
        return "\n".join(lines)


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z']+", str(text).lower())


def _clamp(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 2)


# --------------------------------------------------------------- plan score
def score_plan(segments: Sequence[Dict[str, Any]],
               lines: Sequence[Dict[str, Any]],
               *, source_duration: float = 0.0,
               climax_time: Optional[float] = None,
               ending_time: Optional[float] = None,
               original_audio: str = "mute",
               technical: Optional[Dict[str, Any]] = None,
               caption_events: Optional[Sequence[Dict[str, Any]]] = None,
               transcript_words: Optional[Sequence[str]] = None,
               target_seconds: float = 0.0,
               vision_judgements: Optional[Sequence[Dict[str, Any]]]
               = None,
               ) -> QualityReport:
    """Deterministic rubric over the plan (+ optional output audit data).

    ``technical`` comes from :func:`audit_output`; without it the
    audio/captions/technical dimensions score the plan only and are
    capped, because an unmeasured render must not claim full marks.
    """
    technical = technical or {}
    flaws: List[Flaw] = []
    scores = {d: 10.0 for d in WEIGHTS}

    def flaw(dim, sev, code, msg, beat=None, repair="",
             penalty=None):
        flaws.append(Flaw(dim, sev, code, msg, beat, repair))
        scores[dim] -= (SEVERITY_PENALTY[sev]
                        if penalty is None else penalty)

    texts = [str(line.get("text", "")) for line in lines]
    # v13 script-first rubric: dimensions are story / alignment /
    # editing / voice / packaging, measured from line-footage
    # alignment scores, not shot-clause evidence text (v12 sync=0
    # artefact: story nouns absent from a CLIP evidence string).
    script_first = any(l.get("alignment_score") is not None
                       for l in lines)
    if not segments or not lines:
        flaw("story", "critical", "empty", "No beats to score.")
        return QualityReport({d: 0.0 for d in WEIGHTS}, flaws, technical)

    # ---- sync: evidence binding, slice containment, verb/motion, speed
    for i, (seg, line) in enumerate(zip(segments, lines)):
        evidence = str(line.get("evidence", ""))
        # v11: rubric measures temporal binding, not evidence-text
        # overlap. A clause CLIP-verified against its own frames
        # (mean>=0.20, min>=0.17) is bound even if a synonym is
        # absent from the evidence string (v10 sync=0 artefact).
        cc = line.get("clause_clip") or {}
        bound = (cc.get("mean") or 0) >= 0.20 and \
            (cc.get("min") or 0) >= 0.17
        if script_first:
            align_scores = line.get("slice_alignments") or [
                line.get("alignment_score") or 0]
            for a in align_scores:
                if a < 0.185:
                    flaw("sync", "critical", "weak_alignment",
                         f"Slice alignment {a:.3f} below floor; "
                         "footage does not show the line.", i,
                         "replace_beat")
                elif a < 0.22:
                    flaw("sync", "major", "partial_alignment",
                         f"Slice alignment {a:.3f}; partial match "
                         "only.", i, "replace_beat", penalty=0.4)
        for issue in ([] if script_first else
                      evidence_issues(texts[i], evidence)):
            if bound and issue.startswith(
                    ("unsupported", "low_evidence")):
                flaw("sync", "minor", issue,
                     "Evidence-text gap, but clause is CLIP-bound "
                     f"to its frames ({issue}).", i, "rewrite_line")
                continue
            sev = "critical" if issue.startswith("unsupported") else "major"
            flaw("sync", sev, issue,
                 f"Narration not bound to visible evidence ({issue}).",
                 i, "rewrite_line")
        temporal = line.get("temporal") or {}
        for issue in (temporal.get("check") or {}).get("issues", []):
            flaw("sync", "major", f"temporal:{issue}",
                 f"Temporal binding flaw: {issue}.", i,
                 "rewrite_line", penalty=0.35)
        align = line.get("alignment") or {}
        if align.get("peak_frac") is not None and \
                float(align["peak_frac"]) > 0.65:
            flaw("sync", "minor", "subject_peaks_late",
                 "Named subject peaks after 65% of the slice.",
                 i, "retrim_slice")
        if not script_first and (not evidence or
                                 "No dialogue;" in evidence):
            flaw("sync", "critical", "ungrounded",
                 "Beat has no vision/dialogue evidence.", i,
                 "replace_beat")
        lo = float(seg.get("shot_start", seg.get("in", 0)))
        hi = float(seg.get("shot_end", seg.get("out", 0)))
        if not seg.get("shot_spans") and (
                float(seg.get("in", 0)) < lo - 0.05 or
                float(seg.get("out", 0)) > hi + 0.05):
            flaw("sync", "critical", "slice_escapes_shot",
                 "Slice plays neighbouring footage the narration was "
                 "not written for.", i, "retrim_slice")
        shot_span = max(seg.get("shot_spans") or [hi - lo])
        if not script_first and shot_span > 9.0:
            flaw("sync", "major", "long_pseudo_shot",
                 f"Described shot is {shot_span:.1f}s; sub-cuts inside "
                 "it will drift away from the narration.", i,
                 "replace_beat")
        speed = float(seg.get("speed", 1.0))
        if speed < 0.7:
            flaw("sync", "major", "slowmo",
                 f"Playback speed {speed:.2f}x; action crawls under "
                 "the narration.", i, "shorten_line")
        elif speed > 1.35:
            flaw("sync", "minor", "fastmo",
                 f"Playback speed {speed:.2f}x.", i, "retrim_slice")
        motion = float(seg.get("motion", -1))
        verbs = set(_words(texts[i]))
        if motion >= 0:
            if verbs & _STATIONARY and motion > 0.55:
                flaw("sync", "major", "verb_motion_mismatch",
                     "Narration says stationary/still but the shot "
                     f"motion is high ({motion:.2f}).", i, "rewrite_line")
            if verbs & _FAST and motion < 0.03:
                flaw("sync", "major", "verb_motion_mismatch",
                     "Narration claims fast action but the shot is "
                     f"nearly static (motion {motion:.2f}).", i,
                     "rewrite_line")
        ev_verbs = set(_words(evidence))
        if not script_first and (verbs & _FAST) and not (ev_verbs & _FAST) and evidence:
            flaw("sync", "major", "action_not_in_evidence",
                 "Fast-action verb in narration is absent from the "
                 "beat evidence.", i, "rewrite_line")
        if not script_first and (verbs & _STATIONARY) and (ev_verbs & _FAST):
            flaw("sync", "major", "action_contradicts_evidence",
                 "Narration says still; evidence describes fast "
                 "action.", i, "rewrite_line")

    # ---- story: hook, arc, coverage, climax/ending, causality, identity
    hook = texts[0].lower()
    hook_seg = segments[0]
    hook_stakes = any(w in hook for w in _STAKES) or "?" in hook
    hook_visual = float(hook_seg.get("motion", 0)) > 0.08 or \
        float(hook_seg.get("importance", 0)) > 0.45
    if not hook_stakes:
        flaw("story", "critical", "descriptive_hook",
             "Hook is descriptive only: no question, stakes or turn "
             "in the first line.", 0, "rewrite_hook")
    if not hook_visual:
        flaw("story", "major", "weak_hook_visual",
             "Hook shot has low motion/importance; first 3s will not "
             "hold attention.", 0, "replace_beat")
    if float(hook_seg.get("brightness", 0.5)) < 0.08:
        flaw("story", "critical", "black_hook",
             "Hook shot is near-black.", 0, "replace_beat")
    roles = [str(s.get("role", "")) for s in segments]
    for needed in ("hook", "climax", "cliffhanger"):
        if needed not in roles:
            flaw("story", "major", f"missing_{needed}",
                 f"Arc has no {needed} beat.", repair="replace_beat")
    if "?" not in texts[-1]:
        flaw("story", "major", "no_cliffhanger_question",
             "Final line does not end on an unresolved question.",
             len(texts) - 1, "rewrite_line")
    if source_duration > 0:
        first_in = float(segments[0].get("in", 0))
        last_out = float(segments[-1].get("out", 0))
        coverage = (last_out - first_in) / source_duration
        if coverage < 0.55:
            flaw("story", "major", "poor_coverage",
                 f"Beats span only {coverage:.0%} of the source; "
                 "major story material is missing.",
                 repair="replace_beat")
        if not script_first and last_out < source_duration * 0.8:
            flaw("story", "major", "ending_missing",
                 "No beat from the final fifth of the source; the "
                 "ending is never shown.", len(segments) - 1,
                 "replace_beat")
    if climax_time is not None and not script_first:
        near = any(float(s.get("in", 0)) - 6 <= climax_time
                   <= float(s.get("out", 0)) + 6 for s in segments)
        if not near:
            climax_idx = roles.index("climax") if "climax" in roles \
                else len(segments) - 2
            flaw("story", "critical", "climax_not_shown",
                 f"Detected climax at {climax_time:.0f}s is not in "
                 "any selected beat.", climax_idx, "replace_beat")
    causal = sum(1 for t in texts[1:]
                 if t.lower().startswith(_CAUSAL)
                 or any(f" {c}" in t.lower() for c in
                        ("but", "because", "until", "then")))
    if len(texts) > 3 and causal == 0:
        flaw("story", "major", "no_causality",
             "No causal connectors; beats read as disconnected "
             "descriptions.", repair="rewrite_line")
    labels = set()
    for text in texts:
        low = " " + text.lower() + " "
        for label in _IDENTITY_LABELS:
            if f" {label} " in low or f" {label}," in low:
                labels.add(label)
    hero_labels = labels & {"the hero", "hero", "the man", "a man",
                            "the figure", "the lone figure",
                            "the protagonist"}
    if len(hero_labels) > 2:
        flaw("story", "major", "identity_churn",
             f"Protagonist labelled {sorted(hero_labels)} across "
             "beats; viewers read different people.",
             repair="rewrite_line")

    # ---- narration: grammar, truncation, repetition, length
    _repeat_seen = 0
    for i, issues in enumerate(check_explainer_lines(texts)):
        for issue in issues:
            sev = "critical" if issue in (
                "truncated_ending", "gibberish_subject") else "major"
            penalty = None
            if issue.startswith("repeated_phrase"):
                _repeat_seen += 1
                # Cap total repetition damage: v10 narration=0
                # from 8 repeats of one template family.
                penalty = 0.5 if _repeat_seen <= 2 else 0.15
                sev = "minor" if _repeat_seen > 2 else sev
            flaw("narration", sev, issue,
                 f"Line fails playbook check: {issue}.", i,
                 "rewrite_line", penalty=penalty)
    for i, text in enumerate(texts):
        for issue in grammar_issues(text):
            flaw("narration", "major", issue,
                 f"Grammar flaw: {issue}.", i, "rewrite_line")
        words = len(text.split())
        if words < 6:
            flaw("narration", "major", "line_too_short",
                 f"Only {words} words; beat feels empty.", i,
                 "rewrite_line")
        if words > 26:
            flaw("narration", "minor", "line_too_long",
                 f"{words} words; hard to follow at recap pace.", i,
                 "shorten_line")
        if "throughout the frames" in text.lower() or \
                "in the frames" in text.lower():
            flaw("narration", "major", "meta_frames",
                 "Narration talks about 'the frames' (meta).", i,
                 "rewrite_line")

    # ---- voice: wpm, dead air, transcript match
    total_words = sum(len(t.split()) for t in texts)
    narr_seconds = sum(float(l.get("narration_seconds") or 0)
                       for l in lines)
    if narr_seconds > 0:
        wpm = total_words * 60.0 / narr_seconds
        if wpm > 165:
            flaw("voice", "major", "voice_too_fast",
                 f"Narration at {wpm:.0f} wpm (target 140-160).",
                 repair="shorten_line")
        elif wpm < 125:
            flaw("voice", "major", "voice_too_slow",
                 f"Narration at {wpm:.0f} wpm (target 140-160).",
                 repair="rewrite_line")
    for i, (seg, line) in enumerate(zip(segments, lines)):
        if len(segments) != len(lines):
            group_dur = sum(float(x.get("duration", 0))
                            for x in segments
                            if x.get("beat") == i)
            gap = group_dur - float(
                line.get("narration_seconds") or 0)
        else:
            gap = float(seg.get("duration", 0)) - \
                float(line.get("narration_seconds") or 0)
        if gap > 1.1:
            flaw("voice", "major", "dead_air",
                 f"{gap:.1f}s of picture with no narration.", i,
                 "retrim_slice")
    if transcript_words:
        heard = set(_words(" ".join(transcript_words)))
        said = set(_words(" ".join(texts)))
        if said:
            match = len(heard & said) / len(said)
            if match < 0.75:
                flaw("voice", "major", "tts_unintelligible",
                     f"Whisper recovered only {match:.0%} of "
                     "narration words from the render.",
                     repair="rewrite_line")

    # ---- editing: pacing bounds, transitions, crop subject safety
    for i, seg in enumerate(segments):
        dur = float(seg.get("duration", 0))
        if seg.get("shots", 1) > 1:
            dur = dur / int(seg["shots"])  # multi-shot beat: per-shot pace
        if dur > 6.2:
            flaw("editing", "major", "beat_too_long",
                 f"Beat lasts {dur:.1f}s (recap bound 3-6s).", i,
                 "shorten_line")
        if dur < (1.1 if seg.get("shots", 1) > 1 or len(segments) != len(lines) else 2.2):
            flaw("editing", "minor", "beat_too_short",
                 f"Beat lasts {dur:.1f}s; cut feels rushed.", i,
                 "retrim_slice")
        cx = float(seg.get("crop_center_x", 0.5))
        if cx < 0.18 or cx > 0.82:
            flaw("editing", "minor", "crop_subject_edge",
                 f"9:16 crop centre {cx:.2f} risks cutting the "
                 "subject.", i, "retrim_slice")
    transitions = [str(s.get("transition", "")) for s in segments[1:]]
    if len(transitions) >= 4 and len(set(transitions)) == 1:
        flaw("editing", "minor", "transition_monotony",
             "Every cut uses the same transition.",
             repair="fix_editing")

    if target_seconds > 0:
        planned = sum(float(s.get("duration", 0)) for s in segments)
        deviation = abs(planned - target_seconds) / target_seconds
        if deviation > 0.4:
            flaw("story", "critical", "duration_far_from_target",
                 f"Planned {planned:.0f}s vs target "
                 f"{target_seconds:.0f}s; repair loop shrank the "
                 "recap instead of fixing lines.",
                 repair="rewrite_line")
        elif deviation > 0.25:
            flaw("story", "major", "duration_off_target",
                 f"Planned {planned:.0f}s vs target "
                 f"{target_seconds:.0f}s.", repair="rewrite_line")
    genders = set()
    for text in texts:
        if re.search(r"\b(she|her|girl|woman)\b", text, re.I):
            genders.add("female")
        if re.search(r"\b(he|him|his|boy|man)\b", text, re.I):
            genders.add("male")
    if len(genders) > 1 and not script_first:
        flaw("story", "major", "identity_gender_churn",
             "Protagonist gendered both ways across beats (vision "
             "mislabel); identity is inconsistent.",
             repair="rewrite_line")
    from core.explainer.clip_verify import content_free_issues
    for i, text in enumerate(texts):
        for issue in content_free_issues(text):
            flaw("narration", "major", issue,
                 "Content-free narration line says nothing visible: "
                 + text[:90], i, "replace_beat")
    # Consensus confidence (v5): publishable requires verified
    # beats, not single-model descriptions.
    confidences = [float(l.get("confidence", s.get("confidence", -1)))
                   for s, l in zip(segments, lines)]
    known = [c for c in confidences if c >= 0]
    if known and not script_first:
        avg_conf = sum(known) / len(known)
        if avg_conf < 0.65:
            flaw("sync", "major", "low_consensus_confidence",
                 f"Average consensus confidence {avg_conf:.2f} "
                 "(publishable needs >= 0.65).",
                 repair="replace_beat")
        for i, conf in enumerate(confidences):
            if lines[i].get("clip_only_ok"):
                continue  # CLIP-verified anchor, no LLM consensus
            if 0 <= conf < 0.45:
                flaw("sync", "critical", "unverified_beat",
                     f"Beat consensus confidence {conf:.2f} below "
                     "0.45 floor; scene is unverified.", i,
                     "replace_beat")
        from core.explainer.consensus import closed_vocab_issues
        for i, line in enumerate(lines):
            for issue in closed_vocab_issues(
                    texts[i], line.get("consensus") or {}):
                flaw("sync", "critical", issue,
                     "Risky specific narrated without consensus "
                     f"support ({issue}).", i, "rewrite_line")
    # Vision-judge verdicts: a second look at the rendered frames.
    # This is the only check that can catch vision hallucination
    # (description itself wrong), so mismatches are critical.
    for judgement in vision_judgements or []:
        verdict = str(judgement.get("verdict", "")).upper()
        beat_idx = judgement.get("beat")
        if verdict == "MISMATCH":
            flaw("sync", "critical", "vision_judge_mismatch",
                 "Rendered frame does not match narration: "
                 + str(judgement.get("visible", ""))[:140],
                 beat_idx, "replace_beat")
        elif verdict == "PARTIAL":
            flaw("sync", "major", "vision_judge_partial",
                 "Rendered frame only partly matches narration: "
                 + str(judgement.get("visible", ""))[:140],
                 beat_idx, "rewrite_line")

    # ---- audio / captions / technical from the rendered output
    if original_audio == "keep":
        flaw("audio", "critical", "original_audio_kept",
             "Original audio kept under narration (double sound).",
             repair="fix_audio")
    elif original_audio == "duck":
        flaw("audio", "minor", "original_audio_ducked",
             "Original audio ducked, not muted; verify inaudibility.",
             repair="fix_audio")
    if technical:
        _score_technical(technical, scores, flaw)
    else:
        for dim in ("audio", "captions", "technical"):
            scores[dim] = min(scores[dim], 8.0)
        flaw("technical", "minor", "output_not_audited",
             "Rendered output was not audited; audio/captions/"
             "technical capped at 8.0.")
    if caption_events is not None:
        _score_captions(caption_events, scores, flaw)

    return QualityReport({d: _clamp(scores[d]) for d in WEIGHTS},
                         flaws, technical)


def _score_technical(technical, scores, flaw) -> None:
    for kind, label in (("black", "Black frames"),
                        ("freeze", "Frozen frames")):
        for start, end in technical.get(kind, []):
            if end - start >= 0.4:
                flaw("technical", "critical", f"{kind}_frames",
                     f"{label} {start:.2f}-{end:.2f}s in output.",
                     repair="retrim_slice")
            elif end - start >= 0.15:
                flaw("technical", "minor", f"{kind}_frames",
                     f"{label} {start:.2f}-{end:.2f}s in output.",
                     repair="retrim_slice")
    for start, end in technical.get("silence", []):
        if end - start >= 1.2 and start > 0.3:
            flaw("audio", "major", "silence_gap",
                 f"Silence {start:.2f}-{end:.2f}s in output.",
                 repair="fix_audio")
    lufs = technical.get("lufs")
    if lufs is not None:
        if abs(lufs + 16.0) > 2.0:
            flaw("audio", "major", "loudness_off",
                 f"Integrated loudness {lufs:.1f} LUFS (target -16).",
                 repair="fix_audio")
        elif abs(lufs + 16.0) > 1.0:
            flaw("audio", "minor", "loudness_off",
                 f"Integrated loudness {lufs:.1f} LUFS (target -16).",
                 repair="fix_audio")
    tp = technical.get("true_peak")
    if tp is not None and tp > -1.0:
        flaw("audio", "major", "true_peak_hot",
             f"True peak {tp:.1f} dBTP risks clipping on YouTube.",
             repair="fix_audio")
    expected = technical.get("expected_duration")
    actual = technical.get("duration")
    if expected and actual and abs(actual - expected) > 1.0:
        flaw("technical", "critical", "duration_mismatch",
             f"Output {actual:.1f}s vs planned {expected:.1f}s; "
             "assembly collapsed or padded.", repair="fix_editing")
    if technical.get("width", 0) and technical["width"] < 854:
        flaw("technical", "major", "low_resolution",
             f"Output width {technical['width']}px is below HD.",
             repair="fix_editing")


def _score_captions(events, scores, flaw) -> None:
    if not events:
        flaw("captions", "critical", "no_captions",
             "No caption events in the render.", repair="fix_captions")
        return
    prev_end = -1.0
    for event in events:
        dur = event["end"] - event["start"]
        chars = len(event.get("text", ""))
        if dur < 0.7:
            flaw("captions", "minor", "caption_too_brief",
                 f"Caption '{event.get('text', '')[:30]}' shown "
                 f"{dur:.2f}s.", repair="fix_captions", penalty=0.25)
        if dur > 0 and chars / dur > 21:
            flaw("captions", "minor", "caption_too_dense",
                 f"Caption at {chars / dur:.0f} chars/s "
                 "(readable <=21).", repair="fix_captions",
                 penalty=0.25)
        if chars > 46:
            flaw("captions", "minor", "caption_too_wide",
                 f"Caption line {chars} chars.", repair="fix_captions")
        if event["start"] < prev_end - 0.05:
            flaw("captions", "minor", "caption_overlap",
                 "Caption events overlap.", repair="fix_captions")
        prev_end = max(prev_end, event["end"])
    alignment = events[0].get("alignment")
    if alignment is not None and alignment not in (2, 5):
        flaw("captions", "major", "caption_not_bottom",
             f"Caption alignment {alignment} is not bottom-centre "
             "safe area.", repair="fix_captions")


# ------------------------------------------------------------ output audit
def _ffmpeg_detect(path: str, filter_expr: str, pattern: str,
                   ) -> List[List[float]]:
    try:
        result = subprocess.run(
            [tool_path("ffmpeg"), "-i", path, "-vf" if "black" in
             filter_expr or "freeze" in filter_expr else "-af",
             filter_expr, "-f", "null", "-"],
            capture_output=True, text=True, timeout=600)
        stderr = result.stderr
    except (OSError, subprocess.TimeoutExpired):
        return []
    intervals: List[List[float]] = []
    starts = [float(m) for m in re.findall(
        pattern + r"_start: ?([0-9.]+)", stderr)]
    ends = [float(m) for m in re.findall(
        pattern + r"_end: ?([0-9.]+)", stderr)]
    for start, end in zip(starts, ends):
        intervals.append([round(start, 3), round(end, 3)])
    return intervals


def measure_loudness(path: str) -> Dict[str, Optional[float]]:
    try:
        result = subprocess.run(
            [tool_path("ffmpeg"), "-i", path, "-af",
             "loudnorm=print_format=json", "-f", "null", "-"],
            capture_output=True, text=True, timeout=600)
        match = re.search(r"\{\s*\"input_i\".*?\}", result.stderr, re.S)
        if match:
            data = json.loads(match.group(0))
            return {"lufs": float(data["input_i"]),
                    "true_peak": float(data["input_tp"])}
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
        pass
    return {"lufs": None, "true_peak": None}


def parse_ass_captions(path: str) -> List[Dict[str, Any]]:
    """Caption events + style alignment from a rendered ASS file."""
    events: List[Dict[str, Any]] = []
    alignment = None
    try:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return events
    for line in text.splitlines():
        if line.startswith("Style: Caption"):
            parts = line.split(",")
            try:
                alignment = int(parts[18])
            except (IndexError, ValueError):
                alignment = None
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            if len(parts) < 10 or parts[3].strip() != "Caption":
                continue

            def secs(value: str) -> float:
                h, m, s = value.strip().split(":")
                return int(h) * 3600 + int(m) * 60 + float(s)
            clean = re.sub(r"\{[^}]*\}", "", parts[9]).strip()
            events.append({"start": secs(parts[1]),
                           "end": secs(parts[2]), "text": clean,
                           "alignment": alignment})
    return events


def audit_output(path: str, segments: Sequence[Dict[str, Any]] = (),
                 *, expected_duration: Optional[float] = None,
                 frame_dir: Optional[str] = None,
                 ) -> Dict[str, Any]:
    """Measure the rendered file: detects, loudness, probe, beat frames."""
    from core.explainer.analysis import probe_media
    technical: Dict[str, Any] = {}
    try:
        probe = probe_media(path)
        technical.update({"duration": probe["duration"],
                          "width": probe["width"],
                          "height": probe["height"],
                          "fps": probe["fps"]})
    except Exception as exc:
        technical["probe_error"] = str(exc)[:200]
    if expected_duration:
        technical["expected_duration"] = expected_duration
    technical["black"] = _ffmpeg_detect(
        path, "blackdetect=d=0.12:pix_th=0.10", "black")
    technical["freeze"] = _ffmpeg_detect(
        path, "freezedetect=n=-60dB:d=0.8", "freeze")
    technical["silence"] = _ffmpeg_detect(
        path, "silencedetect=noise=-45dB:d=0.8", "silence")
    technical.update(measure_loudness(path))
    if frame_dir and segments:
        technical["beat_frames"] = extract_beat_frames(
            path, segments, frame_dir)
    return technical


def extract_beat_frames(path: str, segments: Sequence[Dict[str, Any]],
                        frame_dir: str) -> List[Dict[str, Any]]:
    """Start/mid/end frame per beat from the OUTPUT, with brightness.

    This is the self-review evidence: what a viewer actually sees while
    each narration line plays. Near-black frames are flagged here even
    if blackdetect thresholds miss them.
    """
    out = Path(frame_dir)
    out.mkdir(parents=True, exist_ok=True)
    cursor = 0.0
    records: List[Dict[str, Any]] = []
    try:
        import cv2
    except Exception:
        return records
    capture = cv2.VideoCapture(path)
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    for i, seg in enumerate(segments):
        dur = float(seg.get("duration", 0))
        start = float(seg.get("timeline_start", cursor))
        frames = []
        for label, frac in (("start", 0.12), ("mid", 0.5),
                            ("end", 0.88)):
            t = start + dur * frac
            capture.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(frame, (320, int(
                320 * frame.shape[0] / max(1, frame.shape[1]))))
            file = out / f"beat{i:02d}_{label}.jpg"
            cv2.imwrite(str(file), small,
                        [cv2.IMWRITE_JPEG_QUALITY, 82])
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            frames.append({"label": label, "time": round(t, 3),
                           "path": str(file),
                           "brightness": round(float(gray.mean()) / 255,
                                               3)})
        records.append({"beat": i, "role": seg.get("role", ""),
                        "frames": frames})
        cursor = start + dur
    capture.release()
    return records


# ------------------------------------------------------------ repair plan
_REPAIR_ORDER = {"replace_beat": 0, "rewrite_hook": 1, "rewrite_line": 2,
                 "shorten_line": 3, "retrim_slice": 4,
                 "fix_captions": 5, "fix_audio": 6, "fix_editing": 7}


def plan_repairs(report: QualityReport,
                 max_actions: int = 8) -> List[Dict[str, Any]]:
    """Deduplicated, ordered repair actions from a quality report."""
    seen = set()
    actions: List[Dict[str, Any]] = []
    ranked = sorted(report.flaws,
                    key=lambda f: ({"critical": 0, "major": 1,
                                    "minor": 2}[f.severity],
                                   _REPAIR_ORDER.get(f.repair, 9)))
    for flaw in ranked:
        if not flaw.repair:
            continue
        key = (flaw.repair, flaw.beat)
        if key in seen:
            continue
        seen.add(key)
        actions.append({"action": flaw.repair, "beat": flaw.beat,
                        "code": flaw.code, "reason": flaw.message,
                        "severity": flaw.severity})
        if len(actions) >= max_actions:
            break
    return actions


def judge_beat_frames(provider, beat_frames, segments, lines,
                      cache_path=None):
    """Vision-judge rendered beat frames against narration.

    Deterministic checks cannot catch a hallucinated description;
    asking a vision model "does this frame show what the narration
    says?" can. One labelled contact sheet = one vision call for all
    beats (per-beat calls are minutes each on CPU). Cached by sheet
    content + narration text.
    """
    import hashlib
    if provider is None or not hasattr(provider,
                                       "generate_with_images"):
        return []
    mids = []
    for record in beat_frames:
        frames = record.get("frames", [])
        mid = next((f for f in frames if f["label"] == "mid"),
                   frames[0] if frames else None)
        mids.append(mid)
    if not any(mids):
        return []
    cache = {}
    if cache_path and Path(cache_path).is_file():
        try:
            cache = json.loads(Path(cache_path).read_text(
                encoding="utf-8"))
        except (ValueError, OSError):
            cache = {}
    sheet_bytes = b""
    sheet_path = None
    try:
        import cv2
        import numpy as np
        cell_w, cell_h, label_h = 256, 144, 20
        cols = 2
        rows = (len(mids) + cols - 1) // cols
        sheet = np.full((rows * (cell_h + label_h), cols * cell_w, 3),
                        255, dtype=np.uint8)
        for i, mid in enumerate(mids):
            y = (i // cols) * (cell_h + label_h)
            x = (i % cols) * cell_w
            cv2.putText(sheet, f"BEAT {i + 1}", (x + 8, y + 17),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 2)
            img = cv2.imread(mid["path"]) if mid else None
            if img is not None:
                sheet[y + label_h:y + label_h + cell_h,
                      x:x + cell_w] = cv2.resize(img, (cell_w, cell_h))
        sheet_path = str(Path(mids[0]["path"]).parent
                         / "judge_sheet.jpg") if mids[0] else None
        if sheet_path:
            cv2.imwrite(sheet_path, sheet,
                        [cv2.IMWRITE_JPEG_QUALITY, 85])
            sheet_bytes = Path(sheet_path).read_bytes()
    except Exception:
        sheet_path = None
    if not sheet_path:
        return []
    texts = [str(line.get("text", "")) for line in lines]
    # v13 script-first rubric: dimensions are story / alignment /
    # editing / voice / packaging, measured from line-footage
    # alignment scores, not shot-clause evidence text (v12 sync=0
    # artefact: story nouns absent from a CLIP evidence string).
    script_first = any(l.get("alignment_score") is not None
                       for l in lines)
    key = hashlib.sha256(sheet_bytes + "|".join(texts).encode()
                         ).hexdigest()[:20]
    if key in cache:
        return cache[key]
    listing = "\n".join(f"BEAT {i + 1} narration: \"{t}\""
                         for i, t in enumerate(texts))
    prompt = (
        "This contact sheet shows one frame per beat, labelled "
        "BEAT 1..N. For each beat, does the frame actually show "
        "what its narration describes? Be strict: wrong person, "
        "wrong object or wrong action is MISMATCH; partly right "
        "is PARTIAL.\n" + listing + "\nAnswer exactly one line "
        "per beat: 'N: VERDICT: MATCH|PARTIAL|MISMATCH | VISIBLE: "
        "<one concrete sentence of what is really in that frame>'. "
        "No preamble.")
    raw = ""
    for max_width in (0, 640, 448):
        path = sheet_path
        if max_width:
            try:
                import cv2 as _cv2
                img = _cv2.imread(sheet_path)
                if img is not None and img.shape[1] > max_width:
                    scale = max_width / img.shape[1]
                    img = _cv2.resize(
                        img, (max_width, int(img.shape[0] * scale)))
                    path = sheet_path.replace(
                        ".jpg", f"_s{max_width}.jpg")
                    _cv2.imwrite(path, img,
                                 [_cv2.IMWRITE_JPEG_QUALITY, 82])
            except Exception:
                path = sheet_path
        try:
            raw = provider.generate_with_images(prompt, [path])
            if raw and raw.strip():
                break
        except Exception:
            raw = ""
    if not raw or not raw.strip():
        return []
    # Small vision models rarely keep the exact line format; accept
    # any ordered VERDICT occurrences, with VISIBLE text after each.
    found = list(re.finditer(
        r"VERDICT:\s*(MATCH|PARTIAL|MISMATCH)"
        r"(?:\s*\|?\s*VISIBLE:\s*([^\n]+))?",
        raw or "", re.I))
    if len(found) < len(texts):
        # Small judges often answer in prose ("does not match",
        # "partly matches") instead of the verdict format. Accept
        # ordered prose verdicts rather than failing every beat.
        prose = []
        for line in str(raw or "").splitlines():
            low = line.lower()
            if "mismatch" in low or "does not match" in low or \
                    "doesn't match" in low or "not match" in low:
                prose.append(("MISMATCH", line.strip()))
            elif "partial" in low or "partly" in low:
                prose.append(("PARTIAL", line.strip()))
            elif "match" in low:
                prose.append(("MATCH", line.strip()))
        if len(prose) > len(found):
            class _M:  # minimal match shim
                def __init__(self, verdict, visible):
                    self._v, self._t = verdict, visible
                def group(self, i):
                    return self._v if i == 1 else self._t
            found = [_M(v, t) for v, t in prose]
    judgements = []
    for i in range(len(texts)):
        if i < len(found):
            judgements.append({
                "beat": i,
                "verdict": found[i].group(1).upper(),
                "visible": (found[i].group(2) or "").strip()[:200]
                           or "judge gave no visible description"})
        else:
            judgements.append({"beat": i, "verdict": "MISMATCH",
                               "visible": "judge gave no verdict "
                                          "for this beat"})
    # Per-beat fallback: re-judge PARTIAL/MISMATCH beats alone with
    # their start/mid/end frames (bounded), so a sheet-level error
    # does not condemn a correct beat -- and a confirmed mismatch
    # stays critical.
    fallback_budget = 2  # per-beat vision calls are minutes on CPU
    for judgement in judgements:
        if judgement["verdict"] == "MATCH":
            continue
        if fallback_budget <= 0:
            break
        fallback_budget -= 1
        if judgement["verdict"] == "MISMATCH" and \
                "judge gave no verdict" not in judgement["visible"]:
            # A reasoned sheet MISMATCH is never overturned by one
            # re-ask; only PARTIAL / missing verdicts get a second
            # per-beat look.
            continue
        i = judgement["beat"]
        record = beat_frames[i] if i < len(beat_frames) else {}
        frames = [f["path"] for f in record.get("frames", [])]
        if not frames:
            continue
        try:
            raw_one = provider.generate_with_images(
                "These frames are the start, middle and end of one "
                "recap beat. Narration says: \"" + texts[i] + "\". "
                "Does the picture show that? Answer exactly: "
                "'VERDICT: MATCH|PARTIAL|MISMATCH | VISIBLE: "
                "<one concrete sentence>'. Be strict about wrong "
                "person, object or action.", frames)
        except Exception:
            continue
        found_one = re.search(
            r"VERDICT:\s*(MATCH|PARTIAL|MISMATCH)"
            r"(?:\s*\|?\s*VISIBLE:\s*([^\n]+))?",
            raw_one or "", re.I)
        if found_one:
            judgement["verdict"] = found_one.group(1).upper()
            judgement["visible"] = (
                found_one.group(2) or judgement["visible"]
            ).strip()[:200]
            judgement["per_beat"] = True
    cache[key] = judgements
    if cache_path:
        try:
            Path(cache_path).write_text(json.dumps(cache, indent=1),
                                        encoding="utf-8")
        except OSError:
            pass
    return judgements
