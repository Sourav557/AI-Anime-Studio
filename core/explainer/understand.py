"""Understanding stage: importance, vision batching, arc, characters.

Vision calls are the expensive part on a local model, so keyframes are
importance-sampled (motion + dialogue + novelty + faces) with temporal
coverage, then described in small batches. Character names come only from
the user bible matched against dialogue/vision text (core.ai.characters) --
the model is never trusted to invent identity.
"""
from __future__ import annotations

import re
import threading
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.ai.characters import (CharacterEntry, extract_names_from_text,
                                match_character)
from core.explainer.analysis import (Analysis, ExplainerError, Progress,
                                     check_cancel, hamming)

ARC_ROLES = ("hook", "setup", "escalation", "climax", "cliffhanger")


def shot_importance(shot: Dict[str, Any],
                    prev_hash: Optional[int] = None) -> float:
    """0..~1.4 story-importance score for beat/vision selection."""
    motion = min(1.0, float(shot.get("motion", 0.0)) * 2.2)
    dialogue = min(1.0, float(shot.get("dialogue_words", 0)) / 14.0)
    audio = float(shot.get("audio_energy", 0.0))
    faces = min(1.0, float(shot.get("faces", 0)) / 2.0)
    novelty = 0.5
    if prev_hash is not None:
        novelty = min(1.0, hamming(int(shot.get("hash", 0)), prev_hash) / 32.0)
    quality = float(shot.get("sharpness", 0.5))
    brightness = float(shot.get("brightness", 0.5))
    if brightness < 0.06 or brightness > 0.97:
        quality *= 0.4  # black/white flash frames carry no story
    duration = float(shot.get("duration", 0.0))
    dur_factor = 1.0 if 1.2 <= duration <= 14 else (0.55 if duration < 1.2
                                                    else 0.8)
    score = (0.30 * dialogue + 0.22 * motion + 0.14 * novelty
             + 0.12 * audio + 0.10 * faces + 0.12 * quality)
    return round(score * dur_factor, 4)


def score_shots(analysis: Analysis) -> None:
    prev: Optional[int] = None
    for shot in analysis.shots:
        shot["importance"] = shot_importance(shot, prev)
        prev = int(shot.get("hash", 0))


def select_vision_shots(shots: Sequence[Dict[str, Any]], limit: int
                        ) -> List[Dict[str, Any]]:
    """Importance sampling with temporal coverage for long episodes.

    Greedy: repeatedly take the shot maximising importance discounted by
    proximity to already-picked shots, so a 24-minute episode spends its
    vision budget across the whole arc instead of one fight scene.
    """
    candidates = [s for s in shots if s.get("keyframe")
                  and s.get("keyframe_unique", True)]
    if len(candidates) <= limit:
        return list(candidates)
    span = max(1.0, max(s["end"] for s in candidates)
               - min(s["start"] for s in candidates))
    picked: List[Dict[str, Any]] = []
    remaining = list(candidates)
    while remaining and len(picked) < limit:
        def value(shot: Dict[str, Any]) -> float:
            if not picked:
                return float(shot["importance"])
            nearest = min(abs(shot["start"] - p["start"]) for p in picked)
            coverage = min(1.0, nearest / (span / max(1, limit)))
            return float(shot["importance"]) * (0.15 + 0.85 * coverage ** 1.5)
        best = max(remaining, key=value)
        picked.append(best)
        remaining.remove(best)
    return sorted(picked, key=lambda s: s["start"])


def default_vision_limit(duration: float) -> int:
    """Bounded vision budget: ~1 keyframe / 20s, clamped 8..48."""
    return int(max(8, min(48, round(duration / 20.0))))


def _small_keyframe(path: str, width: int = 288) -> str:
    """Downscaled copy for vision calls: image tokens dominate CPU time."""
    try:
        import cv2
        from pathlib import Path
        source = Path(path)
        small = source.with_name(source.stem + f"_small{width}.jpg")
        if small.is_file():
            return str(small)
        image = cv2.imread(path)
        if image is None or image.shape[1] <= width:
            return path
        height = int(image.shape[0] * width / image.shape[1])
        cv2.imwrite(str(small), cv2.resize(image, (width, height)),
                    [cv2.IMWRITE_JPEG_QUALITY, 82])
        return str(small)
    except Exception:
        return path


def describe_keyframes(analysis: Analysis, provider, series: str = "",
                       bible: Sequence[CharacterEntry] = (),
                       limit: Optional[int] = None, batch: int = 2,
                       vision_width: int = 288,
                       progress: Progress = None,
                       cancel: Optional[threading.Event] = None) -> int:
    """Batch-describe sampled keyframes with a vision provider.

    Returns how many shots got a visual description. Provider failures are
    non-fatal: dialogue evidence alone can still ground the script.
    """
    if provider is None or not hasattr(provider, "generate_with_images"):
        return 0
    score_shots(analysis)
    chosen = select_vision_shots(
        analysis.shots, limit or default_vision_limit(analysis.duration))
    names = ", ".join(e.name for e in bible)
    described = 0
    for offset in range(0, len(chosen), max(1, batch)):
        check_cancel(cancel)
        group = chosen[offset:offset + max(1, batch)]
        prompt = (
            f"You are analysing frames from the anime series "
            f"'{series or 'unknown'}' in story order. "
            + (f"Known characters: {names}. Use a name only if the person "
               "clearly matches; otherwise describe them specifically. "
               if names else "")
            + f"There are {len(group)} images. For each image write one "
            "line, numbered exactly like '1: ...', describing who is "
            "present, what they are doing, the emotion and the place, in "
            "one concrete sentence. No preamble, no extra lines.")
        try:
            raw = provider.generate_with_images(
                prompt, [_small_keyframe(s["keyframe"], vision_width)
                         for s in group])
        except Exception:
            continue
        rows = _parse_numbered(raw, len(group))
        for shot, text in zip(group, rows):
            if text:
                shot["visual"] = text[:400]
                described += 1
        if progress:
            progress("understand",
                     0.7 + 0.1 * min(1.0, (offset + len(group))
                                     / max(1, len(chosen))),
                     f"Vision {min(offset + len(group), len(chosen))}"
                     f"/{len(chosen)} keyframes")
    attach_characters(analysis, bible)
    return described


def _parse_numbered(raw: str, count: int) -> List[str]:
    rows = [""] * count
    text = raw or ""
    for line in text.splitlines():
        match = re.match(
            r"\s*(?:beat|row|image|frame)?\s*(\d+)\s*[:.)-]\s*(.+)",
            line, re.I)
        if match:
            index = int(match.group(1)) - 1
            if 0 <= index < count and not rows[index]:
                rows[index] = match.group(2).strip()
    if not any(rows):
        # Small models often drop numbering and emit one structured
        # block per row; split on the WHO: field marker in order.
        blocks = re.split(r"(?=WHO\s*:)", text)
        blocks = [re.sub(r"\s+", " ", b).strip() for b in blocks
                  if "WHO" in b[:12]]
        for i, block in enumerate(blocks[:count]):
            rows[i] = block
    if count == 1 and not rows[0] and text.strip():
        rows[0] = text.strip().splitlines()[0][:400]
    return rows


def _edit_distance(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 99
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        new = [i]
        for j, cb in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1,
                           row[j - 1] + (ca != cb)))
        row = new
    return row[-1]


def _phonetic_key(word: str) -> str:
    """Consonant skeleton: Khun/Cun/Kun -> kn, Rak/Rack -> rk, Bam/Bem -> bm."""
    w = word.lower().strip("'")
    w = w.replace("ph", "f").replace("kh", "k").replace("ck", "k")
    w = re.sub(r"c(?=[aou])", "k", w)
    w = re.sub(r"(?<=.)h", "", w)          # drop non-initial h
    w = re.sub(r"(.)\1+", r"\1", w)        # collapse doubles
    if len(w) > 2:                          # drop inner vowels
        w = w[0] + re.sub(r"[aeiou]", "", w[1:-1]) + w[-1]
        w = re.sub(r"[aeiou]$", "", w) if len(w) > 2 else w
    return w


def normalize_dialogue_names(analysis: Analysis,
                             bible: Sequence[CharacterEntry]) -> int:
    """Repair whisper name mangling against the bible (BAM/Bem -> Bam).

    Small whisper models hear invented anime names phonetically; without
    this the narration quotes 'CUN' and 'RAC' and the factuality gate
    rejects correct lines. Only close matches (edit distance <=2, or a
    shared 2-letter prefix for short names) are rewritten.
    """
    if not bible:
        return 0
    names = [e.name for e in bible]
    changed = 0

    def fix(text: str) -> str:
        nonlocal changed

        stop = {"am", "is", "are", "the", "and", "you", "will", "wait",
                "then", "where", "what", "this", "that", "with", "from",
                "can", "could", "come", "came", "kin", "ken", "back",
                "rock", "beam", "boom", "roar", "roars", "roared"}

        def replace(match: "re.Match") -> str:
            nonlocal changed
            token = match.group(0)
            low = token.lower().strip("'")
            for name in names:
                if low == name.lower():
                    if token != name:
                        changed += 1
                    return name
            # Fuzzy repair only for name-like tokens (capitalised or
            # shouted by whisper), never ordinary words: "am" is one
            # edit from "Bam" but is not Bam.
            if low in stop or not (token[:1].isupper() or token.isupper()):
                return token
            # Phonetic skeleton match first (Cun/Kun -> Khun): whisper
            # hears invented names by sound, not spelling.
            key = _phonetic_key(low)
            for name in names:
                if key and key == _phonetic_key(name):
                    changed += 1
                    return name
            best, best_dist = None, 99
            for name in names:
                dist = _edit_distance(low, name.lower())
                if dist < best_dist:
                    best, best_dist = name, dist
            if best and (best_dist <= 1
                         or (best_dist == 2 and len(low) >= 3
                             and low[:2] == best.lower()[:2])):
                changed += 1
                return best
            # De-shout remaining ALL-CAPS whisper words.
            if len(token) > 2 and token.isupper():
                return token.capitalize()
            return token

        return re.sub(r"[A-Za-z][A-Za-z']*", replace, text or "")

    for segment in analysis.dialogue:
        segment["text"] = fix(segment.get("text", ""))
    for shot in analysis.shots:
        if shot.get("dialogue"):
            shot["dialogue"] = fix(shot["dialogue"])
    return changed


def attach_characters(analysis: Analysis,
                      bible: Sequence[CharacterEntry]) -> None:
    """Name shots from bible matches in dialogue/vision evidence only."""
    if not bible:
        return
    for shot in analysis.shots:
        evidence = f"{shot.get('dialogue', '')} {shot.get('visual', '')}"
        names = extract_names_from_text(evidence, list(bible))
        if not names:
            match = match_character(evidence, list(bible))
            if match:
                names = [match.name]
        shot["characters"] = names


def arc_role(index: int, total: int) -> str:
    """Hook/setup/escalation/climax/cliffhanger by beat position."""
    if total <= 1:
        return "hook"
    if index == 0:
        return "hook"
    if index == total - 1:
        return "cliffhanger"
    if total >= 5 and index == total - 2:
        return "climax"
    if index < max(2, (total + 2) // 3):
        return "setup"
    return "escalation"


def story_arc(beats: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Segment selected beats into the recap-playbook arc."""
    total = len(beats)
    return [{"beat": i, "role": arc_role(i, total),
             "shot_id": beat["shot"]["id"],
             "source_start": beat["shot"]["start"],
             "source_end": beat["shot"]["end"]}
            for i, beat in enumerate(beats)]


# ------------------------------------------------- beat-bound vision
def _beat_frames(source: str, shot: Dict[str, Any], width: int = 224,
                 count: int = 3) -> List[str]:
    """Start/mid/end frames of a beat's shot, downscaled for vision.

    Cached beside the shot keyframe by shot id + width, so a resumed
    run never re-extracts or re-describes the same beat.
    """
    from pathlib import Path
    keyframe = shot.get("keyframe") or ""
    base = Path(keyframe).parent if keyframe else Path("/tmp")
    # Describe the exact slice that will play, not the whole shot:
    # a beat may carry a provisional slice (in/out) from the engine.
    start = float(shot.get("slice_in", shot["start"]))
    end = float(shot.get("slice_out", shot["end"]))
    span = max(0.1, end - start)
    times = ([start + span * 0.5] if count == 1 else
             [start + span * f for f in (0.15, 0.5, 0.85)][:count])
    paths: List[str] = []
    try:
        import cv2
        cap = cv2.VideoCapture(source)
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        for i, t in enumerate(times):
            out = base / f"{shot['id']}_beat{i}_w{width}.jpg"
            if not out.is_file():
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                if frame.shape[1] > width:
                    h = int(frame.shape[0] * width / frame.shape[1])
                    frame = cv2.resize(frame, (width, h))
                cv2.imwrite(str(out), frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 82])
            if out.is_file():
                paths.append(str(out))
        cap.release()
    except Exception:
        pass
    if not paths and keyframe:
        paths = [_small_keyframe(keyframe, width)]
    return paths


def _vision_cache_path(shot: Dict[str, Any]):
    from pathlib import Path
    keyframe = shot.get("keyframe") or ""
    return (Path(keyframe).parent / "vision_cache.json"
            if keyframe else None)


def _vision_cache_key(shot: Dict[str, Any]) -> str:
    # Key by described slice, not shot id alone: shot ids shift when
    # cut detection changes, and a stale id hit would ground narration
    # in a different scene's description.
    return (f"{shot['id']}@{float(shot.get('slice_in', shot['start'])):.1f}"
            f"-{float(shot.get('slice_out', shot['end'])):.1f}")


def _cached_visual(shot: Dict[str, Any]) -> str:
    import json
    path = _vision_cache_path(shot)
    if path and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return str(data.get(_vision_cache_key(shot), ""))
        except (ValueError, OSError):
            return ""
    return ""


def _store_visual(shot: Dict[str, Any], text: str) -> None:
    import json
    path = _vision_cache_path(shot)
    if not path:
        return
    try:
        data = {}
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
        data[_vision_cache_key(shot)] = text
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except (ValueError, OSError):
        pass


def _sanitize_visual_names(text: str, bible, series: str = "") -> str:
    """Vision models invent names ("Alice") for unnamed characters.

    Replace proper names that are not in the bible/series with a
    neutral descriptor so narration never asserts a false identity.
    """
    allowed = {e.name.lower() for e in bible}
    allowed |= {w.lower() for w in re.findall(r"[A-Za-z]+", series)}
    allowed |= {"who", "action", "setting", "objects", "emotion",
                "the", "a", "an", "hero", "cityscape", "sunset",
                "sunrise", "buildings", "river", "sky", "landscape",
                "chamber", "window", "room", "night", "day", "crowd",
                "people", "group", "open", "dark", "large", "small"}
    def fix(match):
        word = match.group(0)
        return word if word.lower() in allowed else "the figure"
    # Capitalized words mid-sentence, plus the WHO field value:
    # other field starts ("SETTING: Cityscape...") are nouns, not names.
    text = re.sub(r"(?<=WHO: )([A-Z][a-z]{2,})\b", fix, text)
    text = re.sub(r"(?<=ACTION: )([A-Z][a-z]{2,})\b", fix, text)
    return re.sub(r"(?<=[a-z,] )([A-Z][a-z]{2,})\b", fix, text)


def describe_beats(analysis: Analysis, beats: Sequence[Dict[str, Any]],
                   provider, series: str = "",
                   bible: Sequence[CharacterEntry] = (),
                   vision_width: int = 224, frames_per_beat: int = 3,
                   retries: int = 1, montage: bool = False,
                   progress: Progress = None,
                   cancel: Optional[threading.Event] = None) -> int:
    """Vision-describe the exact shots the narration will play over.

    This is the grounding fix: previously vision sampled ~1 keyframe
    per 20s independently of beat selection, so most beats had no
    visual evidence at all and the script invented a generic duel.
    Now every selected beat gets a structured description (who, action,
    setting, objects, emotion, change across start/mid/end frames)
    before any narration is written. Failures are recorded on
    ``analysis.warnings`` instead of being silently swallowed.
    """
    if provider is None or not hasattr(provider, "generate_with_images"):
        analysis.warnings.append(
            "vision unavailable: provider has no image support")
        return 0
    names = ", ".join(e.name for e in bible)
    if montage:
        # Chunked sheets (4 beats each): larger cells, far less
        # row-copying by small vision models than one tall sheet.
        total = 0
        beat_list = list(beats)
        for offset in range(0, len(beat_list), 4):
            total = _describe_beats_montage(
                analysis, beat_list[offset:offset + 4], provider,
                series, bible, vision_width, frames_per_beat,
                progress, cancel, already=total)
        return total
    described = 0
    for index, beat in enumerate(beats):
        check_cancel(cancel)
        shot = beat["shot"]
        if shot.get("visual"):
            described += 1
            continue
        cached = _cached_visual(shot)
        if cached:
            shot["visual"] = _sanitize_visual_names(cached, bible,
                                                     series)
            described += 1
            continue
        frames = _beat_frames(analysis.source, shot, vision_width,
                              frames_per_beat)
        if not frames:
            analysis.warnings.append(
                f"vision: no frames extractable for {shot['id']}")
            continue
        prompt = (
            f"These {len(frames)} frames are the start, middle and end "
            f"of one shot from '{series or 'an anime'}'. Describe ONLY "
            "what is visible, in this exact format on one line: "
            "WHO: <people/characters visible, appearance> | "
            "ACTION: <what they do, and how it changes across the "
            "frames> | SETTING: <place, time of day, weather> | "
            "OBJECTS: <notable visible objects> | EMOTION: <mood>. "
            + (f"Known characters: {names}; use a name only on a clear "
               "match. " if names else "")
            + "Never invent objects, weapons or people that are not "
            "in the frames. If it is a title card or empty landscape, "
            "say so plainly.")
        text = ""
        last_error = ""
        for _attempt in range(retries + 1):
            try:
                raw = provider.generate_with_images(prompt, frames)
                text = re.sub(r"\s+", " ", (raw or "")).strip()[:500]
                if len(text) >= 25:
                    break
                last_error = "empty/short vision response"
                text = ""
            except Exception as exc:  # recorded, not swallowed
                last_error = str(exc)[:160]
        if text:
            shot["visual"] = _sanitize_visual_names(text, bible,
                                                     series)
            _store_visual(shot, text)
            described += 1
        else:
            analysis.warnings.append(
                f"vision failed for {shot['id']}: {last_error}")
        if progress:
            progress("understand",
                     0.7 + 0.1 * (index + 1) / max(1, len(beats)),
                     f"Vision beat {index + 1}/{len(beats)}")
    attach_characters(analysis, bible)
    return described


def beat_grounding(beats: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """How many beats have real evidence (vision or dialogue)."""
    total = len(beats)
    visual = sum(1 for b in beats if b["shot"].get("visual"))
    dialogue = sum(1 for b in beats if b["shot"].get("dialogue"))
    grounded = sum(1 for b in beats
                   if b["shot"].get("visual")
                   or b["shot"].get("dialogue"))
    return {"beats": total, "visual": visual, "dialogue": dialogue,
            "grounded": grounded,
            "coverage": round(grounded / total, 3) if total else 0.0}


def _describe_beats_montage(analysis, beats, provider, series, bible,
                            vision_width, frames_per_beat, progress,
                            cancel, already: int = 0) -> int:
    """All beats in ONE contact-sheet image, one vision call.

    Local vision models charge ~1000 image tokens per image minimum
    (qwen2.5vl in Ollama), so per-beat calls are minutes each on CPU.
    A labelled grid (row = beat, columns = start/mid/end) grounds
    every beat for roughly one image's cost. Slightly lower detail
    than per-beat calls; ideal for CPU, optional on GPU.
    """
    from pathlib import Path
    pending = []
    described = already
    for beat in beats:
        shot = beat["shot"]
        if shot.get("visual"):
            described += 1
            continue
        cached = _cached_visual(shot)
        if cached:
            shot["visual"] = _sanitize_visual_names(cached, bible,
                                                     series)
            described += 1
            continue
        pending.append(beat)
    if not pending:
        attach_characters(analysis, bible)
        return described
    try:
        import cv2
        import numpy as np
    except Exception as exc:
        analysis.warnings.append(f"vision montage unavailable: {exc}")
        return described
    cell_w, cell_h, label_h = 384, 216, 22
    cols = max(1, frames_per_beat)
    sheet = np.full((len(pending) * (cell_h + label_h),
                     cols * cell_w, 3), 255, dtype=np.uint8)
    for row, beat in enumerate(pending):
        frames = _beat_frames(analysis.source, beat["shot"],
                              cell_w, cols)
        y = row * (cell_h + label_h)
        cv2.putText(sheet, f"BEAT {row + 1}", (8, y + 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        for col in range(cols):
            path = frames[min(col, len(frames) - 1)] if frames else ""
            img = cv2.imread(path) if path else None
            if img is None:
                continue
            img = cv2.resize(img, (cell_w, cell_h))
            sheet[y + label_h:y + label_h + cell_h,
                  col * cell_w:(col + 1) * cell_w] = img
    keyframe = pending[0]["shot"].get("keyframe") or "/tmp/k.jpg"
    sheet_path = str(Path(keyframe).parent / "beat_montage.jpg")
    cv2.imwrite(sheet_path, sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    names = ", ".join(e.name for e in bible)
    prompt = (
        f"This contact sheet has {len(pending)} rows labelled BEAT 1 "
        f"to BEAT {len(pending)}; each row shows the start, middle "
        f"and end frames of one shot from '{series or 'an anime'}', "
        "in story order. For EACH row write exactly one line: "
        "'N: WHO: <people visible, appearance> | ACTION: <what they "
        "do, change across the row> | SETTING: <place, weather, "
        "time> | OBJECTS: <visible objects> | EMOTION: <mood>'. "
        + (f"Known characters: {names}; name only on clear match. "
           if names else "")
        + "Describe ONLY what is visible in that row. Rows are "
        "DIFFERENT moments: never copy the previous row's "
        "description; if the setting changes (rain, night, "
        "landscape, machine, vehicle), say so. Never invent "
        "weapons, people or objects. Title cards and empty "
        "landscapes must be called that. No preamble.")
    check_cancel(cancel)
    try:
        raw = provider.generate_with_images(prompt, [sheet_path])
    except Exception as exc:
        analysis.warnings.append(
            f"vision montage failed: {str(exc)[:160]}")
        return described
    try:
        (Path(sheet_path).parent / "beat_montage_raw.txt").write_text(
            raw or "", encoding="utf-8")
    except OSError:
        pass
    rows = _parse_numbered(raw, len(pending))
    for beat, text in zip(pending, rows):
        text = re.sub(r"\s+(BEAT\s*\d+\s*)?N:\s*$", "", re.sub(r"\s+", " ", text or "").strip())[:500]
        if len(text) >= 25:
            beat["shot"]["visual"] = text
            _store_visual(beat["shot"], text)
            described += 1
        else:
            analysis.warnings.append(
                f"vision montage: no description for "
                f"{beat['shot']['id']}")
    if progress:
        progress("understand", 0.8,
                 f"Vision montage {described} beats described")
    attach_characters(analysis, bible)
    return described


def story_map(analysis: Analysis) -> Dict[str, Any]:
    """Whole-film story map: climax + ending candidates from signals.

    Climax = late-film peak of motion/audio/dialogue/novelty (the
    moment a recap must show); ending = strongest shot in the final
    fifth. Beat selection and the quality rubric both consume this so
    "climax not shown" is measured, not vibes.
    """
    score_shots(analysis)
    shots = [s for s in analysis.shots if s["duration"] >= 0.5]
    if not shots:
        return {"climax_time": None, "ending_time": None, "shots": 0}
    duration = max(analysis.duration, shots[-1]["end"], 1.0)

    def energy(shot: Dict[str, Any]) -> float:
        centre = (shot["start"] + shot["end"]) / 2.0
        position = centre / duration
        # Climax lives in the back half; weight peaks there, but a
        # huge early peak (cold-open fight) can still win.
        # Peak weight around 75-90% (climax), decaying into the
        # ending/credits tail so a moving final landscape does not
        # outscore the actual dramatic peak.
        if position < 0.45:
            late = 0.45
        elif position <= 0.9:
            late = 0.55 + 0.75 * position
        else:
            late = max(0.35, 1.22 - (position - 0.9) * 6.0)
        return late * (
            0.34 * min(1.0, float(shot.get("motion_peak",
                                         shot.get("motion", 0))) * 1.6)
            + 0.22 * float(shot.get("audio_energy", 0))
            + 0.24 * min(1.0, float(shot.get("dialogue_words", 0)) / 14)
            + 0.20 * float(shot.get("importance", 0)))

    climax = max(shots, key=energy)
    tail = [s for s in shots if s["start"] >= duration * 0.8] or shots[-1:]
    ending = max(tail, key=lambda s: float(s.get("importance", 0))
                 + 0.2 * float(s.get("motion", 0)))
    return {
        "climax_time": round((climax["start"] + climax["end"]) / 2, 3),
        "climax_shot": climax["id"],
        "climax_energy": round(energy(climax), 3),
        "ending_time": round((ending["start"] + ending["end"]) / 2, 3),
        "ending_shot": ending["id"],
        "shots": len(shots),
        "dialogue_shots": sum(1 for s in shots if s.get("dialogue")),
    }


# ------------------------------------------------- consensus vision (v5)
def candidate_pool(analysis: Analysis, count: int,
                   oversample: int = 3) -> List[Dict[str, Any]]:
    """Oversampled candidate shots: top shots per story window.

    v5 describes 2-3x more shots than the recap needs and discards
    ambiguous/hallucinated ones, instead of narrating whatever the
    first selection happened to pick.
    """
    score_shots(analysis)
    shots = [s for s in analysis.shots
             if 1.8 <= float(s["duration"]) <= 12.0
             and float(s.get("brightness", 0.5)) >= 0.08] \
        or list(analysis.shots)
    from core.explainer.shot_script import effective_story_end
    duration = max(effective_story_end(analysis.shots,
                                       analysis.duration), 1.0)
    shots = [s for s in shots if float(s["start"]) < duration] or shots
    pool: List[Dict[str, Any]] = []
    used = set()
    per_window = max(1, oversample)
    for i in range(count):
        lo, hi = duration * i / count, duration * (i + 1) / count
        window = [s for s in shots if s["id"] not in used
                  and lo <= (s["start"] + s["end"]) / 2 < hi]
        window.sort(key=lambda s: -float(s.get("importance", 0))
                    - (0.2 if 3.0 <= s["duration"] <= 6.5 else 0.0)
                    + (0.4 if s["duration"] > 9.0 else 0.0))
        for shot in window[:per_window]:
            used.add(shot["id"])
            pool.append({"shot": shot, "window": i})
    # Climax/ending candidates must be in the pool even if their
    # window already filled with prettier shots.
    smap = story_map(analysis)
    for key in ("climax_shot", "ending_shot"):
        shot = next((s for s in shots if s["id"] == smap.get(key)),
                    None)
        if shot is not None and shot["id"] not in used:
            pool.append({"shot": shot, "window": count - 1})
            used.add(shot["id"])
    pool.sort(key=lambda c: c["shot"]["start"])
    return pool


def _consensus_cache(shot):
    from pathlib import Path
    keyframe = shot.get("keyframe") or ""
    return (Path(keyframe).parent / "consensus_cache.json"
            if keyframe else None)


def _checklist_sheet(analysis, candidates, provider, prompt,
                     frame_fractions, vision_width, label):
    """One contact-sheet checklist call for a chunk of candidates.

    Returns {shot_id: facts}. Rows are labelled N and the model must
    answer one compact line per row; unparseable rows stay unknown
    (lowering confidence) rather than being guessed.
    """
    from pathlib import Path
    from core.explainer.consensus import parse_checklist
    try:
        import cv2
        import numpy as np
    except Exception:
        return {}
    cell_w, cell_h, label_h = 320, 180, 22
    cols = max(1, len(frame_fractions))
    sheet = np.full((len(candidates) * (cell_h + label_h),
                     cols * cell_w, 3), 255, dtype=np.uint8)
    for row, cand in enumerate(candidates):
        shot = cand["shot"]
        start = float(shot.get("slice_in", shot["start"]))
        end = float(shot.get("slice_out", shot["end"]))
        frames = _beat_frames(analysis.source, shot, cell_w, 3)
        # frame_fractions picks which of start/mid/end this pass sees:
        # pass A mid only, pass B start+end -- independent evidence.
        picked = []
        for frac in frame_fractions:
            idx = 0 if frac < 0.34 else (1 if frac < 0.67 else 2)
            if frames:
                picked.append(frames[min(idx, len(frames) - 1)])
        y = row * (cell_h + label_h)
        cv2.putText(sheet, f"ROW {row + 1}", (8, y + 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        for col, path in enumerate(picked[:cols]):
            img = cv2.imread(path)
            if img is not None:
                sheet[y + label_h:y + label_h + cell_h,
                      col * cell_w:(col + 1) * cell_w] = \
                    cv2.resize(img, (cell_w, cell_h))
    keyframe = candidates[0]["shot"].get("keyframe") or "/tmp/k.jpg"
    sheet_path = str(Path(keyframe).parent
                     / f"consensus_sheet_{label}.jpg")
    cv2.imwrite(sheet_path, sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    full_prompt = (
        f"This sheet has {len(candidates)} rows labelled ROW 1 to "
        f"ROW {len(candidates)}. Each row is a DIFFERENT moment. "
        "For EACH row answer exactly one line:\n"
        "'N: PEOPLE=<0|1|2|many|unknown> SUBJECT=<man|woman|person|"
        "group|none|unknown> ACTION=<standing|walking|running|"
        "flying|falling|sitting|holding|reaching|watching|talking|"
        "fighting|climbing|pointing|turning|none|unknown> "
        "SETTING=<city|indoors|landscape|sky|night|bridge|rooftop|"
        "forest|desert|unknown> OBJECT=<glowing object|device|"
        "building|tree|vehicle|weapon|none|unknown> "
        "CLEAR=<yes|no>'\n"
        "Choose unknown whenever unsure. Never invent people, "
        "objects, gender or actions. Rows differ: never copy the "
        "previous row. No preamble.\n" + prompt)
    raw = ""
    last_error = ""
    for attempt, max_width in enumerate((0, 640, 448)):
        path = sheet_path
        if max_width:
            small = cv2.imread(sheet_path)
            if small is not None and small.shape[1] > max_width:
                scale = max_width / small.shape[1]
                small = cv2.resize(
                    small, (max_width,
                            int(small.shape[0] * scale)))
                path = sheet_path.replace(".jpg", f"_s{max_width}.jpg")
                cv2.imwrite(path, small,
                            [cv2.IMWRITE_JPEG_QUALITY, 82])
        try:
            raw = provider.generate_with_images(full_prompt, [path])
            if raw and raw.strip():
                break
            last_error = "empty response"
        except Exception as exc:
            last_error = str(exc)[:140]
    if not raw or not raw.strip():
        analysis.warnings.append(
            f"consensus vision {label} failed: {last_error}")
        return {}
    try:
        (Path(sheet_path).parent
         / f"consensus_sheet_{label}_raw.txt").write_text(
            raw or "", encoding="utf-8")
    except OSError:
        pass
    results: Dict[str, Any] = {}
    text = str(raw or "")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    # Format 1: one numbered KEY=value line per row.
    numbered = {}
    for ln in lines:
        match = re.match(r"\s*(?:ROW\s*)?(\d+)\s*[:.)]\s*(.*)",
                         ln, re.I)
        if match and "=" in match.group(2):
            numbered[int(match.group(1))] = match.group(2)
    # Format 2: sequential PEOPLE:/SUBJECT:/... blocks (small models
    # ignore row numbering but keep order). Split on PEOPLE fields.
    blocks = re.split(r"(?=PEOPLE\s*[:=])", text, flags=re.I)
    blocks = [b for b in blocks if re.search(r"PEOPLE\s*[:=]", b, re.I)]
    for row, cand in enumerate(candidates):
        if row + 1 in numbered:
            chunk = numbered[row + 1]
        elif row < len(blocks):
            chunk = blocks[row]
        else:
            chunk = ""
        normalised = re.sub(r"(\w+)\s*=", r"\1: ", chunk)
        results[cand["shot"]["id"]] = parse_checklist(normalised)
    return results


def describe_candidates_consensus(
        analysis: Analysis, candidates: List[Dict[str, Any]],
        provider, second_provider=None, series: str = "",
        bible: Sequence[CharacterEntry] = (),
        vision_width: int = 224, chunk: int = 7,
        progress: Progress = None,
        cancel: Optional[threading.Event] = None) -> int:
    """Describe each candidate twice independently; keep consensus.

    Pass A: primary provider, mid frame. Pass B: second provider if
    given (cross-model consensus), else primary provider on
    start+end frames with a different prompt. Temperature is forced
    to 0 where the provider supports it. Results are cached by
    slice + model names. Returns candidates with any consensus.
    """
    import json as _json
    from core.explainer.consensus import (CHECKLIST_PROMPT,
                                          CHECKLIST_PROMPT_B,
                                          consensus_facts)
    if provider is None or not hasattr(provider,
                                       "generate_with_images"):
        analysis.warnings.append(
            "consensus vision unavailable: no image provider")
        return 0
    for prov in (provider, second_provider):
        if prov is not None and hasattr(prov, "temperature"):
            prov.temperature = 0.0
    model_a = getattr(provider, "model", "primary")
    model_b = getattr(second_provider, "model", model_a + "-passB")
    pending = []
    done = 0
    for cand in candidates:
        shot = cand["shot"]
        cache_path = _consensus_cache(shot)
        key = (f"{_vision_cache_key(shot)}|{model_a}|{model_b}")
        cand["consensus_key"] = key
        if cache_path and cache_path.is_file():
            try:
                data = _json.loads(cache_path.read_text(
                    encoding="utf-8"))
                if key in data:
                    cand["consensus"] = data[key]
                    done += 1
                    continue
            except (ValueError, OSError):
                pass
        pending.append(cand)
    for offset in range(0, len(pending), chunk):
        check_cancel(cancel)
        batch = pending[offset:offset + chunk]
        facts_a = _checklist_sheet(
            analysis, batch, provider, CHECKLIST_PROMPT, (0.5,),
            vision_width, f"a{offset}")
        facts_b = _checklist_sheet(
            analysis, batch, second_provider or provider,
            CHECKLIST_PROMPT_B, (0.15, 0.85), vision_width,
            f"b{offset}")
        # v11: a failed/empty chunk (model down, sheet too big)
        # is retried in halves once -- v10 Sintel lost whole
        # story windows to two failed chunks, then cached the
        # empty result as confidence 0 forever.
        for facts, prov, prompt, fracs, tag in (
                (facts_a, provider, CHECKLIST_PROMPT, (0.5,), "a"),
                (facts_b, second_provider or provider,
                 CHECKLIST_PROMPT_B, (0.15, 0.85), "b")):
            if facts or len(batch) < 2:
                continue
            half = len(batch) // 2
            for j, sub in enumerate((batch[:half], batch[half:])):
                facts.update(_checklist_sheet(
                    analysis, sub, prov, prompt, fracs,
                    vision_width, f"{tag}{offset}r{j}"))
        for cand in batch:
            shot = cand["shot"]
            empty = {"people": "unknown", "subject": "unknown",
                     "action": "unknown", "setting": "unknown",
                     "object": "unknown", "clear": "no"}
            cand["consensus"] = consensus_facts(
                facts_a.get(shot["id"], empty),
                facts_b.get(shot["id"], empty))
            cache_path = _consensus_cache(shot)
            # Never cache an empty/failed consensus: it poisons
            # every later run (Sintel conf=0 windows in v10).
            if cache_path and float(
                    cand["consensus"].get("confidence", 0)) > 0:
                try:
                    data = {}
                    if cache_path.is_file():
                        data = _json.loads(cache_path.read_text(
                            encoding="utf-8"))
                    data[cand["consensus_key"]] = cand["consensus"]
                    cache_path.write_text(
                        _json.dumps(data, indent=1),
                        encoding="utf-8")
                except (ValueError, OSError):
                    pass
            done += 1
        if progress:
            progress("understand", 0.72 + 0.08 * done
                     / max(1, len(candidates)),
                     f"Consensus vision {done}/{len(candidates)} "
                     "candidates")
    return done
