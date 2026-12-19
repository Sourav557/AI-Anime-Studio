"""Human-in-the-loop script review (v9).

Professional recap tools do not render blind: a human approves
the beat sheet first. The engine can stop after planning
(plan_only), emit review.json with a thumbnail per shot, the
clause, role, confidence and verified alternative shots; the UI
(or CLI user) edits clauses / swaps shots / drops shots /
approves; rendering then resumes from the approved plan.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence


def _thumb(source: str, at: float, out: Path) -> str:
    try:
        import cv2
        cap = cv2.VideoCapture(source)
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(at * fps))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return ""
        frame = cv2.resize(frame, (320, 180))
        out.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out), frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return str(out)
    except Exception:
        return ""


def build_review(source: str, lines: Sequence[Dict[str, Any]],
                 segments: Sequence[Dict[str, Any]],
                 alternatives: Sequence[Dict[str, Any]],
                 work: Path, tier: Dict[str, Any]) -> Dict[str, Any]:
    shots = []
    for i, (line, seg) in enumerate(zip(lines, segments)):
        shots.append({
            "index": i, "role": line.get("role", ""),
            "clause": line["text"],
            "confidence": line.get("confidence"),
            # v12 script-first: line/footage alignment evidence
            # shown beside the thumbnail for approval.
            "alignment_score": line.get("alignment_score"),
            "alignment_margin": line.get("alignment_margin"),
            "visual_query": line.get("visual_query", ""),
            "script_action": line.get("script_action", ""),
            "clip_labels": line.get("clip_labels", []),
            "thumbnail": _thumb(
                source, (seg["in"] + seg["out"]) / 2.0,
                work / "review_thumbs" / f"shot_{i:02d}.jpg"),
            "segment": seg, "line": line,
            "drop": False, "swap_to": None,
        })
    alts = []
    for j, alt in enumerate(alternatives[:24]):
        alts.append({
            "id": alt.get("id", f"alt_{j}"),
            "start": alt["start"], "end": alt["end"],
            "shot_id": alt.get("shot_id", ""),
            "shot_start": alt.get("shot_start", alt["start"]),
            "shot_end": alt.get("shot_end", alt["end"]),
            "clip_labels": alt.get("clip_labels", []),
            "confidence": alt.get("confidence"),
            "thumbnail": _thumb(
                source, (alt["start"] + alt["end"]) / 2.0,
                work / "review_thumbs" / f"alt_{j:02d}.jpg"),
        })
    return {"source": source, "tier": tier, "approved": False,
            "shots": shots, "alternatives": alts,
            "instructions": "Edit clause text, set swap_to to an "
                            "alternative id, drop=true to remove, "
                            "then approved=true and render with "
                            "--approved-plan review.json"}


def apply_review(review: Dict[str, Any]):
    """Approved review -> (lines, segments). Raises if unapproved."""
    if not review.get("approved"):
        raise ValueError("Script review not approved; refusing to "
                         "render an unreviewed script.")
    alts = {a["id"]: a for a in review.get("alternatives", [])}
    lines: List[Dict[str, Any]] = []
    segments: List[Dict[str, Any]] = []
    for shot in review["shots"]:
        if shot.get("drop"):
            continue
        line, seg = dict(shot["line"]), dict(shot["segment"])
        clause = str(shot.get("clause", "")).strip()
        if clause:
            line["text"] = clause
            line["words"] = len(clause.split())
            line["human_edited"] = clause != shot["line"]["text"]
        swap = shot.get("swap_to")
        if swap and swap in alts:
            alt = alts[swap]
            span = seg["out"] - seg["in"]
            seg["in"] = alt["start"]
            seg["out"] = alt["start"] + min(span, alt["end"] - alt["start"])
            seg["shot_id"] = alt["shot_id"]
            seg["shot_start"], seg["shot_end"] = \
                alt["shot_start"], alt["shot_end"]
            seg["human_swapped"] = swap
        seg["beat"] = len(lines)
        seg["narration_index"] = len(lines)
        lines.append(line)
        segments.append(seg)
    if len(lines) < 4:
        raise ValueError("Approved script has fewer than 4 shots.")
    cursor = 0.0
    for seg in segments:
        seg["timeline_start"] = round(cursor, 3)
        cursor += seg["duration"] - float(
            seg.get("transition_seconds", 0.08))
    return lines, segments


def save_review(review: Dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review, indent=2), encoding="utf-8")
    return path


def load_review(path: str) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
