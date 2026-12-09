"""Phase 2 perception enrichment: transcript-aware shots and character bank."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

from core.storycore.schema import CharacterRecord, SceneRecord, ShotRecord


def assign_transcript(shots: Iterable[ShotRecord], words: Iterable[dict],
                      scenes: Iterable[SceneRecord] = ()) -> List[ShotRecord]:
    """Attach overlapping transcript words to shots and scene summaries."""
    shot_rows = sorted(shots, key=lambda item: item.start)
    word_rows = sorted(words, key=lambda item: float(item.get("start", 0)))
    for shot in shot_rows:
        shot.action = ""
        text = [str(word.get("text", "")).strip()
                for word in word_rows
                if float(word.get("end", 0)) > shot.start
                and float(word.get("start", 0)) < shot.end]
        cleaned = []
        for token in text:
            if cleaned and token.lower() == cleaned[-1].lower():
                continue
            cleaned.append(token)
        if cleaned:
            shot.action = " ".join(cleaned)[:500]
    for scene in scenes:
        scene.summary = ""
        text = [shot.action for shot in shot_rows
                if scene.start <= shot.start <= scene.end and shot.action]
        if text:
            scene.summary = " ".join(text)[:800]
    return shot_rows


def _histogram(frame) -> List[float]:
    import cv2
    small = cv2.resize(frame, (64, 64))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [8, 8], [0, 180, 0, 256])
    import numpy as np
    vector = hist.flatten()
    norm = float(vector.sum()) or 1.0
    return [float(value) / norm for value in vector]


def build_character_bank(shots: Iterable[ShotRecord], limit: int = 60,
                         threshold: float = 0.86) -> List[CharacterRecord]:
    """Anonymous character clusters from face crops; no identity names."""
    try:
        import cv2
        from core.agent.media_analysis import detect_faces
        import numpy as np
    except Exception:
        return []
    bank: List[CharacterRecord] = []
    for shot in list(shots)[:limit]:
        capture = cv2.VideoCapture(shot.source)
        capture.set(cv2.CAP_PROP_POS_MSEC,
                    max(0.0, (shot.start + shot.end) / 2.0) * 1000)
        ok, frame = capture.read()
        capture.release()
        if not ok:
            continue
        # save an in-memory crop by writing a temporary JPEG
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(suffix=".jpg", delete=False) as handle:
            cv2.imwrite(handle.name, frame)
            faces = detect_faces(handle.name)
            try:
                Path(handle.name).unlink(missing_ok=True)
            except PermissionError:
                pass
        for x, y, w, h in faces:
            crop = frame[max(0, y):y + h, max(0, x):x + w]
            if crop.size == 0:
                continue
            vector = _histogram(crop)
            match = None
            for character in bank:
                similarity = float(np.dot(vector, character.appearance))
                if similarity >= threshold:
                    match = character
                    break
            if match is None:
                match = CharacterRecord(
                    f"char_{len(bank) + 1:03d}",
                    f"Character {len(bank) + 1}", appearance=vector)
                bank.append(match)
            shot.characters.append(match.id)
            shot.scene_id = shot.scene_id
    return bank


def enrich_episode(cache_path: str, transcribe: bool = True,
                   model_size: str = "tiny", character_limit: int = 40
                   ) -> Dict[str, Any]:
    path = Path(cache_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    memory = data["memory"]
    shots = [ShotRecord.from_dict(item) for item in memory["shots"]]
    scenes = [SceneRecord.from_dict(item) for item in memory["scenes"]]
    words = []
    if transcribe:
        from core.transcribe import transcribe_video
        words = transcribe_video(
            data["source"], model_size=model_size,
            language="en", beam_size=5, vad_filter=True)
        shots = assign_transcript(shots, words, scenes)
    characters = build_character_bank(shots[:character_limit])
    memory["shots"] = [shot.to_dict() for shot in shots]
    memory["scenes"] = [scene.to_dict() for scene in scenes]
    memory["characters"] = [item.to_dict() for item in characters]
    memory["transcript_words"] = words
    data["memory"] = memory
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"shots": len(shots), "scenes": len(scenes),
            "words": len(words), "characters": len(characters),
            "cache": str(path)}
