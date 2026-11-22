"""Commercial voice profile and pronunciation handling."""
from __future__ import annotations

import re
from typing import Any, Dict

from core.project import Project

DEFAULT_VOICE_PROFILE: Dict[str, Any] = {
    "provider": "edge",
    "voice": "en-US-AvaMultilingualNeural",
    "rate": "-2%",
    "pitch": "+0Hz",
    "style": "conversational",
    "pronunciation": {},
    "master": True,
}


def get_voice_profile(project: Project) -> Dict[str, Any]:
    profile = dict(DEFAULT_VOICE_PROFILE)
    configured = project.settings.get("voice_profile")
    if isinstance(configured, dict):
        profile.update(configured)
    # Legacy flat keys remain supported.
    for source, target in (
        ("voice", "voice"), ("voice_rate", "rate"),
        ("voice_pitch", "pitch"), ("tts_provider", "provider"),
        ("pronunciation", "pronunciation"), ("voice_master", "master"),
    ):
        if project.settings.get(source) not in (None, ""):
            profile[target] = project.settings[source]
    return profile


def profile_for_segment(project: Project, segment,
                        base: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Pick a character voice when the segment names a mapped character."""
    profile = dict(base or get_voice_profile(project))
    mapping = project.settings.get("character_voices") or {}
    for character in getattr(segment, "characters", []) or []:
        name = str(character).strip()
        override = mapping.get(name)
        if isinstance(override, dict):
            profile.update(override)
            break
        if isinstance(override, str) and override:
            profile["voice"] = override
            break
    return profile


def apply_pronunciation(text: str, lexicon: Dict[str, str] | None) -> str:
    result = text or ""
    for word, spoken in (lexicon or {}).items():
        if not word or not spoken:
            continue
        result = re.sub(
            rf"(?<!\w){re.escape(str(word))}(?!\w)",
            str(spoken), result, flags=re.IGNORECASE)
    return result
