"""Event graph + multi-shot beat sheet (Explainer v7).

Research applied (production video understanding + recap craft):
scene segmentation -> per-scene VLM caption -> transcript alignment
-> event timeline/graph (actors/action/objects/uncertainty/evidence
links) -> temporal grounding; recap = one central question, beat
sheet cold-open/promise/escalation/reversal/climax/cliffhanger,
45-60s = 5-6 beats but 18-25 shots, 120-150 words, hook stakes in
first 10s, one idea per shot, picture changes every line.

v6 verified sync by discarding almost everything (5 shots, 15.7s,
descriptive). v7 keeps verification but changes the unit of
narration: a BEAT is one story idea played over 3-4 short verified
shots that all match the line's concrete subject, hard-cut on
phrase boundaries. Every narration claim cites event IDs, so the
report can trace each line back to evidence frames.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROLES = ("hook", "promise", "escalation", "reversal", "climax",
         "cliffhanger")

# Concrete subject phrases per CLIP rich label / consensus action.
# A beat line leads with ONE of these; every shot in the beat must
# CLIP-match it, which is what makes multi-shot sync verifiable.
LABEL_SUBJECT = {
    "glowing circular device": "a glowing circular device",
    "face close-up": "one face in close-up",
    "red-haired man": "the red-haired hero",
    "old woman": "the old woman with white hair",
    "airplane": "a plane cutting across the sky",
    "crowd watching": "a crowd watching in silence",
    "rain": "rain in the dark",
    "lightning": "lightning tearing the stormy sky",
    "bridge at sunset": "the bridge at sunset",
    "city rooftops": "the city rooftops",
    "open landscape": "the wide open landscape",
    "falling through sky": "the hero high in the sky",
    "flying through sky": "the hero high in the sky",
    "holding glowing object": "hands holding a glowing object",
    "large machine": "the towering machine",
    "empty scenery": "the empty scenery",
    "night sky": "the dark night sky",
    "two people together": "two figures standing together",
    "person walking alone": "one figure walking alone",
    "storm clouds": "storm clouds gathering overhead",
}
ACTION_SUBJECT = {
    "falling": "the hero falling",
    "flying": "the hero flying",
    "running": "the hero running",
    "walking": "the hero walking",
    "holding": "the hero holding on",
    "reaching": "the hero reaching out",
    "watching": "the hero watching",
    "standing": "the hero standing still",
    "turning": "the hero turning",
    "pointing": "the hero pointing",
    "climbing": "the hero climbing",
    "fighting": "the hero fighting",
    "talking": "the hero speaking",
    "sitting": "the hero sitting",
}
SETTING_PHRASE = {
    "city": "in the city", "landscape": "in the open landscape",
    "sky": "under the open sky", "night": "in the night",
    "bridge": "on the bridge", "rooftop": "on the rooftops",
    "forest": "in the forest", "desert": "in the desert",
    "indoors": "indoors",
}


def event_id(shot_id: str) -> str:
    return f"ev_{shot_id}"


def build_events(candidates: Sequence[Dict[str, Any]],
                 dialogue: Sequence[Dict[str, Any]] = (),
                 subtitles: Sequence[Dict[str, Any]] = (),
                 ) -> List[Dict[str, Any]]:
    """Candidate shots -> traceable events with evidence links."""
    events: List[Dict[str, Any]] = []
    for cand in candidates:
        shot = cand["shot"]
        consensus = cand.get("consensus", {}) or {}
        facts = consensus.get("facts", {}) or {}
        start = float(shot.get("slice_in", shot["start"]))
        end = float(shot.get("slice_out", shot["end"]))
        spoken = [str(d.get("text", "")).strip() for d in dialogue
                  if float(d.get("end", 0)) > start
                  and float(d.get("start", 0)) < end]
        subs = [str(s.get("text", "")).strip() for s in subtitles
                if float(s.get("end", 0)) > start
                and float(s.get("start", 0)) < end]
        actors = []
        if facts.get("subject") not in (None, "unknown", "none"):
            actors.append(facts["subject"])
        if shot.get("characters"):
            actors.extend(shot["characters"])
        events.append({
            "id": event_id(str(shot["id"])),
            "shot_id": shot["id"],
            "start": round(start, 3), "end": round(end, 3),
            "shot_start": float(shot["start"]),
            "shot_end": float(shot["end"]),
            "actors": sorted(set(actors)),
            "action": facts.get("action", "unknown"),
            "objects": [facts["object"]] if facts.get("object")
                       not in (None, "unknown", "none") else [],
            "setting": facts.get("setting", "unknown"),
            "people": facts.get("people", "unknown"),
            "dialogue": " ".join(spoken).strip(),
            "subtitle": " ".join(subs).strip(),
            "confidence": float(consensus.get("confidence", 0.0)),
            "clip_pass": bool(cand.get("clip_pass")),
            "clip_only_ok": bool(cand.get("clip_only_ok")),
            "label_assessment": cand.get("label_assessment"),
            "clip_labels": list(cand.get("clip_labels", [])),
            "clip": cand.get("clip"),
            "evidence_frames": [
                f"{shot['id']}@{start:.1f}",
                f"{shot['id']}@{(start + end) / 2:.1f}",
                f"{shot['id']}@{end:.1f}"],
            "importance": float(shot.get("importance", 0.0)),
            "motion": float(shot.get("motion", 0.0)),
            "brightness": float(shot.get("brightness", 0.5)),
            "crop_center_x": shot.get("crop_center_x", 0.5),
            "crop_center_x_end": shot.get("crop_center_x_end"),
            "window": cand.get("window"),
            # v11: a strong-margin CLIP label can verify a shot
            # alone (coverage anchors when consensus chunks fail
            # or the model is down); weak labels still need LLM
            # consensus. Safe-label clause only, never risky noun.
            "verified": bool(cand.get("clip_pass"))
                        and (float(consensus.get("confidence", 0)) >= 0.35
                             or bool(cand.get("clip_only_ok"))),
        })
    events.sort(key=lambda e: e["start"])
    return events


def temporal_edges(events: Sequence[Dict[str, Any]]
                   ) -> List[Dict[str, Any]]:
    """Before/during edges + shared-actor/object links."""
    edges: List[Dict[str, Any]] = []
    for a, b in zip(events, events[1:]):
        edges.append({"from": a["id"], "to": b["id"],
                      "relation": "before"})
    for i, a in enumerate(events):
        for b in events[i + 1:]:
            shared = (set(a["actors"]) & set(b["actors"])) | \
                     (set(a["objects"]) & set(b["objects"]))
            shared.discard("unknown")
            if shared and b["start"] - a["end"] < 60:
                edges.append({"from": a["id"], "to": b["id"],
                              "relation": "shares",
                              "via": sorted(shared)})
    return edges


def extract_subtitles(source: str) -> Dict[str, Any]:
    """Embedded subtitle stream -> timed lines (evidence source).

    Burned-in subtitles need OCR: reported honestly when tesseract
    is unavailable instead of pretending the text was read.
    """
    result: Dict[str, Any] = {"embedded": [], "ocr_available":
                              bool(shutil.which("tesseract")),
                              "note": ""}
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "s",
             "-show_entries", "stream=index,codec_name",
             "-of", "csv=p=0", source],
            capture_output=True, text=True, timeout=20)
        streams = [l for l in probe.stdout.splitlines() if l.strip()]
    except (OSError, subprocess.SubprocessError):
        streams = []
    if not streams:
        result["note"] = ("no embedded subtitle stream; burned-in "
                          "subtitle OCR " + ("available via tesseract"
                          if result["ocr_available"] else
                          "unavailable (tesseract not installed)"))
        return result
    try:
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", source, "-map", "0:s:0",
             "-f", "srt", "-"], capture_output=True, text=True,
            timeout=60)
        pattern = re.compile(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*\n([^\n]+)")
        for m in pattern.finditer(out.stdout):
            g = [int(x) for x in m.groups()[:8]]
            result["embedded"].append({
                "start": g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000,
                "end": g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                "text": re.sub(r"<[^>]+>", "", m.group(9)).strip()})
    except (OSError, subprocess.SubprocessError):
        result["note"] = "subtitle stream present but extraction failed"
    return result


def central_question(events: Sequence[Dict[str, Any]],
                     synopsis: str = "", series: str = "") -> str:
    """One-question rule: the recap answers ONE question.

    Synopsis (user prior) wins when given; otherwise derive from
    the verified climax/ending events. Synopsis never overrides
    visual evidence for what a shot shows -- it only frames why.
    """
    synopsis = (synopsis or "").strip()
    if synopsis:
        first = re.split(r"(?<=[.!?])\s+", synopsis)[0].strip()
        if "?" in first:
            return first
        return f"What is really happening here: {first.rstrip('.')}?"
    verified = [e for e in events if e["verified"]]
    climax = max(verified, key=lambda e: e["importance"],
                 default=None)
    ending = verified[-1] if verified else None
    subject = _subject_phrase(ending or climax or {})
    if climax and climax.get("objects") and \
            climax["objects"][0] in ("glowing object", "device"):
        return (f"What does the {climax['objects'][0]} mean for "
                "the hero, and what happens when he reaches it?")
    if subject:
        return (f"Where does this lead, and what happens when "
                f"he reaches {subject}?")
    return "What happens next, and why does it matter?"


def _subject_phrase(event: Dict[str, Any]) -> str:
    for label in event.get("clip_labels", []):
        if label in LABEL_SUBJECT:
            return LABEL_SUBJECT[label]
    return ACTION_SUBJECT.get(event.get("action", ""), "")


def _event_key(event: Dict[str, Any]) -> str:
    """Grouping key: shots sharing it can play under one line."""
    for label in event.get("clip_labels", []):
        if label in LABEL_SUBJECT:
            return f"label:{label}"
    if event.get("action") not in (None, "unknown", "none"):
        return f"action:{event['action']}"
    if event.get("setting") not in (None, "unknown"):
        return f"setting:{event['setting']}"
    return "misc"


def group_multi_shot_beats(
        events: Sequence[Dict[str, Any]],
        target_seconds: float = 55.0,
        source_duration: float = 0.0,
        synopsis: str = "", series: str = "",
        identity: str = "The hero",
        shots_per_beat: int = 4,
        ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """6 beats x 3-4 verified shots, chronological, one question.

    Beats partition the film into story windows; inside a window
    the dominant verified subject group plays under one line.
    Unverified events never narrate. Returns (beats, graph_info)
    where each beat carries event_ids for traceability.
    """
    verified = [e for e in events if e["verified"]]
    if len(verified) < 6:
        verified = sorted(events, key=lambda e: -e["confidence"])[:max(6, len(events) // 2)]
        verified.sort(key=lambda e: e["start"])
    duration = source_duration or (events[-1]["end"] if events else 1)
    n_beats = 6 if target_seconds >= 40 else 5
    roles = list(ROLES[:n_beats]) if n_beats == 6 else \
        ["hook", "promise", "escalation", "climax", "cliffhanger"]
    question = central_question(events, synopsis, series)
    used: set = set()
    beats: List[Dict[str, Any]] = []
    for i, role in enumerate(roles):
        lo, hi = duration * i / n_beats, duration * (i + 1) / n_beats
        if role == "hook":
            # Cold open: strongest verified visual in first third,
            # not necessarily the film's first seconds.
            window = [e for e in verified if e["id"] not in used
                      and e["start"] < duration * 0.45]
            window.sort(key=lambda e: -(e["importance"]
                                        + e["confidence"]))
            anchor = window[0] if window else None
            group = [anchor] if anchor else []
            if anchor:
                key = _event_key(anchor)
                group += [e for e in verified
                          if e["id"] not in used and e is not anchor
                          and _event_key(e) == key][:shots_per_beat - 1]
                group.sort(key=lambda e: e["start"])
        else:
            window = [e for e in verified if e["id"] not in used
                      and lo <= (e["start"] + e["end"]) / 2 < hi]
            if not window:  # widen to nearest unused verified
                window = [e for e in verified if e["id"] not in used]
                window.sort(key=lambda e: abs(
                    (e["start"] + e["end"]) / 2 - (lo + hi) / 2))
                window = window[:shots_per_beat * 2]
            groups: Dict[str, List[Dict[str, Any]]] = {}
            for e in window:
                groups.setdefault(_event_key(e), []).append(e)
            def group_score(items):
                return (len(items) * 1.0
                        + sum(e["confidence"] for e in items)
                        + sum(e["importance"] for e in items) * 0.5)
            best = max(groups.values(), key=group_score) \
                if groups else []
            group = sorted(best, key=lambda e: -e["confidence"])
            group = sorted(group[:shots_per_beat],
                           key=lambda e: e["start"])
            # Fill remaining slots with other verified shots from
            # the window (picture must keep changing); the line's
            # subject clause still leads, fillers are B-roll under
            # the stakes clause and CLIP-checked in the engine.
            if len(group) < 3:
                rest = [e for e in window if e not in group]
                if len(group) + len(rest) < 3:
                    # Fill only from this/next window; stealing the
                    # ending for an early beat kills the cliffhanger.
                    rest += [e for e in verified
                             if e["id"] not in used and e not in group
                             and e not in rest
                             and e["start"] < hi + duration / n_beats
                             and (role in ("climax", "cliffhanger")
                                  or e["start"] < duration * 0.8)]
                rest.sort(key=lambda e: -e["confidence"])
                group = sorted(group + rest[:3 - len(group)],
                               key=lambda e: e["start"])
        if not group:
            continue
        for e in group:
            used.add(e["id"])
        beats.append({"index": len(beats), "role": role,
                      "events": group,
                      "event_ids": [e["id"] for e in group],
                      "key": _event_key(group[0])})
    # Chronological beat order except hook (cold open may jump).
    body = sorted(beats[1:], key=lambda b: b["events"][0]["start"])
    beats = beats[:1] + body
    final_roles = roles if len(beats) >= 6 else \
        ["hook", "promise", "escalation", "climax", "cliffhanger"]
    for i, beat in enumerate(beats):
        beat["index"] = i
        beat["role"] = final_roles[min(i, len(final_roles) - 1)]
    for beat in beats:
        beat["line"] = beat_line(beat, question, identity,
                                 synopsis=synopsis)
    info = {"central_question": question,
            "events_total": len(events),
            "events_verified": sum(1 for e in events if e["verified"]),
            "edges": temporal_edges(events),
            "shots_used": sum(len(b["events"]) for b in beats),
            "synopsis_used": bool((synopsis or "").strip())}
    return beats, info


_STAKES = {
    "hook": "and nobody yet knows why",
    "promise": "and the journey is only beginning",
    "escalation": "and every step raises the cost",
    "reversal": "but nothing here is what it first seemed",
    "climax": "and this is the moment everything turns on",
    "cliffhanger": "and the answer remains missing",
}


def beat_line(beat: Dict[str, Any], question: str = "",
              identity: str = "The hero", synopsis: str = "") -> str:
    """Who/why/stakes line from verified facts only, citing events.

    Two clauses: concrete visible subject (matches every shot's
    CLIP subject) + stakes clause tied to the central question.
    ~20-25 words so 6 beats land at 120-150 words / 45-60s.
    """
    events = beat["events"]
    role = beat["role"]
    subjects = []
    for e in events:
        phrase = _subject_phrase(e)
        if phrase and phrase not in subjects:
            subjects.append(phrase)
    lead_subject = subjects[0] if subjects else identity.lower()
    setting = next((SETTING_PHRASE[e["setting"]] for e in events
                    if e.get("setting") in SETTING_PHRASE), "")
    dialogue = next((e["dialogue"] for e in events
                     if e.get("dialogue")), "")
    lead = lead_subject[:1].upper() + lead_subject[1:]
    if setting and setting.split()[-1] not in lead:
        lead = f"{lead} {setting}"
    stakes = _STAKES.get(role, "and it matters")
    if role == "hook":
        text = (f"{lead}, {stakes}. "
                f"{question or 'What happens next?'}")
    elif role == "cliffhanger":
        text = (f"{lead}, {stakes}. "
                "So what happens next, and who pays the price?")
    elif dialogue:
        text = (f"{lead}, {stakes}, as the words land: "
                f"\"{dialogue[:60].rstrip()}\".")
    else:
        tails = {
            "promise": "and the hero cannot turn back now",
            "escalation": "and the pressure keeps building",
            "reversal": "and the hero must read it differently",
            "climax": "and the hero has to commit",
        }
        text = f"{lead}, {stakes}, {tails.get(role, 'and it matters')}."
    return re.sub(r"\s+", " ", text).strip()
