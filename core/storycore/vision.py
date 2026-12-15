"""Local SmolVLM shot descriptions with per-shot caching."""
from __future__ import annotations
from core.paths import data_dir

import hashlib
import json
from pathlib import Path
from typing import Dict, List

import os
MODEL_ID = os.environ.get(
    "STORYCORE_VLM_MODEL", "HuggingFaceTB/SmolVLM-500M-Instruct")
CACHE = Path(os.path.join(data_dir(), "storycore_vision_cache"))


def _load():
    from transformers import AutoProcessor, AutoModelForImageTextToText
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForImageTextToText.from_pretrained(
        MODEL_ID, torch_dtype="auto")
    return processor, model


def describe_frame(image_path: str, processor=None, model=None) -> str:
    from PIL import Image
    if processor is None or model is None:
        processor, model = _load()
    image = Image.open(image_path)
    messages = [{"role": "user", "content": [
        {"type": "image"},
        {"type": "text", "text": "Describe the characters, action and location "
                                 "in this anime frame in one sentence."}]}]
    prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(text=prompt, images=[image], return_tensors="pt")
    output = model.generate(**inputs, max_new_tokens=40)
    text = processor.batch_decode(output, skip_special_tokens=True)[0]
    return text.split("Assistant:")[-1].strip()


def _cache_key(shot) -> str:
    return hashlib.sha256(
        f"{shot.source}|{shot.start:.2f}|{shot.end:.2f}".encode()).hexdigest()[:20]


def describe_shots(shots, limit: int = 5, out_path: str = "") -> List[dict]:
    import cv2
    CACHE.mkdir(parents=True, exist_ok=True)
    processor = model = None
    rows = []
    for shot in list(shots)[:limit]:
        key = _cache_key(shot)
        cache_file = CACHE / f"{key}.json"
        if cache_file.is_file():
            rows.append(json.loads(cache_file.read_text(encoding="utf-8")))
            continue
        if processor is None:
            processor, model = _load()
        capture = cv2.VideoCapture(shot.source)
        capture.set(cv2.CAP_PROP_POS_MSEC,
                    max(0.0, (shot.start + shot.end) / 2.0) * 1000)
        ok, frame = capture.read()
        capture.release()
        if not ok:
            continue
        frame_path = CACHE / f"{key}.jpg"
        cv2.imwrite(str(frame_path), frame)
        text = describe_frame(str(frame_path), processor, model)
        row = {"shot_id": shot.id, "start": shot.start,
               "end": shot.end, "description": text,
               "frame": str(frame_path)}
        cache_file.write_text(json.dumps(row, indent=2), encoding="utf-8")
        rows.append(row)
        if out_path:
            Path(out_path).write_text(json.dumps(rows, indent=2),
                                      encoding="utf-8")
    return rows


def attach_visuals(memory, bulk_rows, qwen_rows=()) -> int:
    """Attach cached VLM descriptions to shots and their story beats."""
    by_id = {shot.id: shot for shot in memory.shots}
    count = 0
    for row in list(bulk_rows) + list(qwen_rows):
        shot = by_id.get(str(row.get("shot_id", "")))
        if shot is None:
            continue
        shot.visual = str(row.get("description", "")).strip()
        count += 1
    for scene in memory.scenes:
        visuals = [by_id[sid].visual for sid in scene.shot_ids
                   if sid in by_id and by_id[sid].visual]
        if visuals:
            scene.visual = " ".join(visuals)[:1200]
    return count
