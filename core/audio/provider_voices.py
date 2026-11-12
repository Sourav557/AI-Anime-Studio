"""Import commercial provider voice catalogs after credentials are supplied."""
from __future__ import annotations

from typing import Dict, List

import requests

_LOCALE_LANGUAGES = {
    "en-US": "English (US)", "en-GB": "English (UK)", "en-AU": "English (AU)",
    "en-IN": "English (India)", "hi-IN": "Hindi", "es-ES": "Spanish (Spain)",
    "es-MX": "Spanish (Mexico)", "fr-FR": "French", "de-DE": "German",
    "it-IT": "Italian", "pt-BR": "Portuguese (Brazil)", "ja-JP": "Japanese",
    "ko-KR": "Korean", "zh-CN": "Chinese (Mandarin)", "ru-RU": "Russian",
    "ar-SA": "Arabic", "tr-TR": "Turkish", "id-ID": "Indonesian",
    "vi-VN": "Vietnamese", "th-TH": "Thai",
}


def _language(locale: str) -> str:
    return _LOCALE_LANGUAGES.get(locale, locale or "Unknown")


async def _edge_voice_list() -> List[Dict[str, str]]:
    import edge_tts
    result = []
    for item in await edge_tts.list_voices():
        locale = item.get("Locale", "")
        result.append({
            "id": item.get("ShortName", ""),
            "name": item.get("FriendlyName", "").replace("Microsoft ", "").replace(" Online (Natural) - ", " — ") or item.get("ShortName", ""),
            "locale": locale,
            "language": _language(locale),
            "gender": item.get("Gender", "Neutral"),
            "style": "Neural",
            "provider": "Edge",
        })
    return [voice for voice in result if voice["id"]]


def fetch_edge_voices() -> List[Dict[str, str]]:
    import asyncio
    return asyncio.run(_edge_voice_list())


def fetch_azure_voices(key: str, region: str) -> List[Dict[str, str]]:
    if not key or not region:
        raise ValueError("Azure Speech key and region are required")
    url = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/voices/list"
    response = requests.get(
        url, headers={"Ocp-Apim-Subscription-Key": key}, timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(
            f"Azure voice import failed ({response.status_code}): {response.text[:200]}")
    result = []
    for item in response.json():
        locale = item.get("Locale", "")
        result.append({
            "id": item.get("ShortName", ""),
            "name": item.get("DisplayName") or item.get("ShortName", ""),
            "locale": locale,
            "language": _language(locale),
            "gender": item.get("Gender", "Neutral"),
            "style": "Neural",
            "provider": "Azure",
        })
    return [voice for voice in result if voice["id"]]


_OPENAI_VOICES = [
    ("alloy", "Alloy", "Neutral"), ("ash", "Ash", "Male"),
    ("ballad", "Ballad", "Male"), ("coral", "Coral", "Female"),
    ("echo", "Echo", "Male"), ("fable", "Fable", "Neutral"),
    ("nova", "Nova", "Female"), ("onyx", "Onyx", "Male"),
    ("sage", "Sage", "Female"), ("shimmer", "Shimmer", "Female"),
    ("verse", "Verse", "Male"),
]


def fetch_openai_voices(key: str) -> List[Dict[str, str]]:
    if not key:
        raise ValueError("OpenAI API key is required")
    return [{
        "id": voice_id,
        "name": f"{name} (OpenAI)",
        "locale": "en-US",
        "language": "English (US)",
        "gender": gender,
        "style": "Conversational",
        "provider": "OpenAI",
    } for voice_id, name, gender in _OPENAI_VOICES]


def fetch_elevenlabs_voices(key: str) -> List[Dict[str, str]]:
    if not key:
        raise ValueError("ElevenLabs API key is required")
    response = requests.get(
        "https://api.elevenlabs.io/v1/voices",
        headers={"xi-api-key": key}, timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(
            f"ElevenLabs voice import failed ({response.status_code}): {response.text[:200]}")
    result = []
    for item in response.json().get("voices", []):
        labels = item.get("labels") or {}
        result.append({
            "id": item.get("voice_id", ""),
            "name": item.get("name", "ElevenLabs voice"),
            "locale": labels.get("language", "en-US"),
            "language": _language(labels.get("language", "en-US")),
            "gender": str(labels.get("gender", "Neutral")).title(),
            "style": str(labels.get("use_case", "Narrative")).replace("_", " ").title(),
            "provider": "ElevenLabs",
        })
    return [voice for voice in result if voice["id"]]
