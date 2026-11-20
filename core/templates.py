"""Commercial project presets used by Home and New Project."""
from __future__ import annotations

from typing import Dict

TEMPLATES: Dict[str, dict] = {
    "anime_60": {
        "label": "60s anime",
        "name": "60s Anime Recap",
        "type": "video",
        "resolution": (1080, 1920, "9:16"),
        "fps": 30,
        "quality": "Standard (1080p)",
        "description": "Fast vertical anime recap with a strong opening hook.",
        "duration": 60,
        "pacing": "fast",
    },
    "comic_chapter": {
        "label": "Comic chapter",
        "name": "Comic Chapter Recap",
        "type": "comic",
        "resolution": (1080, 1920, "9:16"),
        "fps": 30,
        "quality": "Standard (1080p)",
        "description": "Panel-driven webtoon or manga chapter recap.",
        "duration": 90,
        "pacing": "balanced",
    },
    "vertical_short": {
        "label": "Vertical short",
        "name": "Vertical Short",
        "type": "shorts",
        "resolution": (1080, 1920, "9:16"),
        "fps": 30,
        "quality": "Standard (1080p)",
        "description": "Short 9:16 clip with bold captions.",
        "duration": 30,
        "pacing": "fast",
    },
}
