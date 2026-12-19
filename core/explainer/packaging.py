"""Packaging (v9): thumbnail + title/description/tags SEO.

Thumbnail = best verified frame (importance x confidence) with a
3-word hook. SEO text is built only from the central question,
series name and verified labels -- no invented plot claims.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence


def hook_words(question: str, series: str = "") -> str:
    if series:
        base = [w.upper() for w in series.split()][:2]
        return " ".join((base + ["EXPLAINED", "FINALLY"])[:3]
                        if len(base) < 3 else base)
    words = re.findall(r"[A-Za-z']+", question or "")
    stop = {"where", "does", "this", "what", "happens", "when",
            "the", "and", "will", "can", "a", "an", "he", "she",
            "her", "him", "his", "with", "toward", "through"}
    picked = [w.upper() for w in words if w.lower() not in stop][:3]
    if len(picked) < 3 and series:
        picked += [w.upper() for w in series.split()][:3 - len(picked)]
    picked = (picked + ["WHAT", "HAPPENS", "NEXT"])[:3]
    return " ".join(picked)


def _question_part(question: str) -> str:
    parts = [p.strip() for p in re.split(r"[;.]", question or "")
             if "?" in p]
    return parts[-1] if parts else (question or "")


def seo_pack(series: str, question: str, lines: Sequence[Dict[str, Any]],
             duration: float) -> Dict[str, Any]:
    question = _question_part(question)
    labels: List[str] = []
    for line in lines:
        for label in line.get("clip_labels", []):
            if label not in labels:
                labels.append(label)
    name = series or "Episode"
    title = f"{name} Explained in {max(1, round(duration))} Seconds"
    if question:
        title = f"{question.rstrip('?')}? | {name} Explained"
    story = " ".join(str(l.get("text", "")) for l in lines[:3])
    description = (
        f"{question}\n\n{story}\n\n"
        f"{name} explained: the full story in "
        f"{max(1, round(duration))} seconds, every scene matched "
        f"to the narration."
        + (f" Featuring {', '.join(labels[:5])}." if labels else "")
        + "\n\n#anime #recap #explained")
    tags = [name.lower(), "anime recap", "episode explained",
            "anime explained"] + labels[:8]
    return {"title": title[:100], "description": description,
            "tags": tags, "hook": hook_words(question, series)}


def make_thumbnail(source: str, segments: Sequence[Dict[str, Any]],
                   hook: str, out_path: Path,
                   lines: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    """Best verified frame + bold 3-word hook, 1280x720.

    Prefer bright face/hero shots: a dark wide shot with tiny
    subject is a click-killer even if importance is high."""
    if not segments:
        return {"ok": False, "error": "no segments"}
    def score(i_seg):
        i, seg = i_seg
        beat = int(seg.get("beat", i))
        labels = lines[beat].get("clip_labels", []) \
            if beat < len(lines) else []
        bonus = 0.6 if any("face" in l or "red-haired" in l
                           or "old woman" in l for l in labels) else 0
        role_bonus = 0.5 if seg.get("role") in (
            "climax", "hook") else 0.0
        return (float(seg.get("importance", 0))
                * (0.5 + float(seg.get("confidence", 0.5)))
                + float(seg.get("brightness", 0.5)) + bonus
                + role_bonus
                + float(seg.get("alignment_score", 0) or 0))
    best = max(enumerate(segments), key=score)[1]
    at = (float(best["in"]) + float(best["out"])) / 2.0
    try:
        import cv2
        cap = cv2.VideoCapture(source)
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(at * fps))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return {"ok": False, "error": "frame unreadable"}
        frame = cv2.resize(frame, (1280, 720))
        # Darken lower band, bold outlined hook text.
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 520), (1280, 720), (0, 0, 0), -1)
        frame = cv2.addWeighted(overlay, 0.45, frame, 0.55, 0)
        font, scale, thick = cv2.FONT_HERSHEY_DUPLEX, 2.2, 6
        (tw, th), _ = cv2.getTextSize(hook, font, scale, thick)
        while tw > 1180 and scale > 0.8:
            scale -= 0.2
            (tw, th), _ = cv2.getTextSize(hook, font, scale, thick)
        x, y = (1280 - tw) // 2, 640
        cv2.putText(frame, hook, (x, y), font, scale, (0, 0, 0),
                    thick + 8, cv2.LINE_AA)
        cv2.putText(frame, hook, (x, y), font, scale, (0, 220, 255),
                    thick, cv2.LINE_AA)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 90])
        return {"ok": True, "path": str(out_path), "hook": hook,
                "source_time": round(at, 2), "shot_id": best.get("shot_id")}
    except Exception as exc:  # never fail the render for packaging
        return {"ok": False, "error": str(exc)}


def write_packaging(source: str, out_dir: Path, series: str,
                    question: str, lines: Sequence[Dict[str, Any]],
                    segments: Sequence[Dict[str, Any]],
                    duration: float) -> Dict[str, Any]:
    seo = seo_pack(series, question, lines, duration)
    thumb = make_thumbnail(source, segments, seo["hook"],
                           out_dir / "thumbnail.jpg", lines=lines)
    pack = {**seo, "thumbnail": thumb}
    (out_dir / "packaging.json").write_text(
        json.dumps(pack, indent=2), encoding="utf-8")
    (out_dir / "packaging.md").write_text(
        f"# Title\n{seo['title']}\n\n# Description\n"
        f"{seo['description']}\n\n# Tags\n{', '.join(seo['tags'])}\n",
        encoding="utf-8")
    return pack
