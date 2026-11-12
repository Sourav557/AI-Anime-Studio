"""ElevenLabs voice design and cloning workflows."""
from __future__ import annotations

import os
from typing import List

import requests

_MIME = {
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4",
    ".flac": "audio/flac", ".ogg": "audio/ogg",
}


def design_elevenlabs_voice(key: str, description: str, name: str) -> str:
    if not key:
        raise ValueError("ElevenLabs API key is required")
    if len(description.strip()) < 8:
        raise ValueError("Describe the voice in at least 8 characters")
    headers = {"xi-api-key": key}
    preview = requests.post(
        "https://api.elevenlabs.io/v1/text-to-voice/design",
        headers=headers,
        json={
            "voice_description": description,
            "model_id": "eleven_multilingual_ttv_v2",
            "should_enhance": True,
            "auto_generate_text": True,
        },
        timeout=180,
    )
    if preview.status_code >= 400:
        raise RuntimeError(
            f"Voice design failed ({preview.status_code}): {preview.text[:300]}")
    previews = preview.json().get("previews") or []
    if not previews:
        raise RuntimeError("Voice design returned no previews")
    created = requests.post(
        "https://api.elevenlabs.io/v1/text-to-voice",
        headers=headers,
        json={
            "voice_name": name,
            "voice_description": description,
            "generated_voice_id": previews[0]["generated_voice_id"],
        },
        timeout=120,
    )
    if created.status_code >= 400:
        raise RuntimeError(
            f"Voice creation failed ({created.status_code}): {created.text[:300]}")
    voice_id = created.json().get("voice_id")
    if not voice_id:
        raise RuntimeError("Voice creation returned no voice_id")
    return voice_id


def clone_elevenlabs_voice(key: str, name: str, files: List[str]) -> str:
    if not key:
        raise ValueError("ElevenLabs API key is required")
    if not files:
        raise ValueError("At least one reference audio file is required")
    handles = []
    try:
        for path in files:
            mime = _MIME.get(os.path.splitext(path)[1].lower(), "audio/mpeg")
            handles.append(("files", (os.path.basename(path),
                                      open(path, "rb"), mime)))
        response = requests.post(
            "https://api.elevenlabs.io/v1/voices/add",
            headers={"xi-api-key": key},
            data={"name": name, "description": "Anime AI Studio clone",
                  "remove_background_noise": "false"},
            files=handles,
            timeout=300,
        )
    finally:
        for _, (_, handle, _) in handles:
            handle.close()
    if response.status_code >= 400:
        raise RuntimeError(
            f"Voice clone failed ({response.status_code}): {response.text[:300]}")
    voice_id = response.json().get("voice_id")
    if not voice_id:
        raise RuntimeError("Voice clone returned no voice_id")
    return voice_id
