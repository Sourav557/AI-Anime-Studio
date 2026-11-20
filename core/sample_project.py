"""Create a small, real sample project for first-run onboarding."""
from __future__ import annotations

import os
from typing import Optional

from core.project import (
    Audio, Project, Segment, Visual, save_project,
)


def sample_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Anime AI Studio", "Samples")


def create_sample_project(destination: Optional[str] = None) -> str:
    """Write a two-panel comic sample and return its project path."""
    pages = [
        os.path.abspath(os.path.join("samples", "comic_pages", "page_1.jpg")),
        os.path.abspath(os.path.join(
            "samples", "comic_pages", "page_1_draw_2.jpg")),
    ]
    missing = [path for path in pages if not os.path.exists(path)]
    if missing:
        raise FileNotFoundError(
            "Sample panels are missing: " + ", ".join(missing))
    path = destination or os.path.join(
        sample_dir(), "Sample Recap.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    project = Project(
        name="Sample Recap",
        source_type="comic",
        story_so_far=(
            "A courier discovers that the city's missing king is hiding "
            "inside the archive."),
    )
    project.source_files = pages
    project.settings.update({
        "language": "en",
        "voice": "en-US-ChristopherNeural",
        "llm": "mock",
        "width": 1080,
        "height": 1920,
        "resolution": "1080x1920",
        "fps": 30,
        "aspect_ratio": "9:16",
        "project_type": "comic",
        "quality_preset": "Standard (1080p)",
        "script_approved": True,
        "sample_project": True,
    })
    project.segments = [
        Segment(
            id=1,
            visual=Visual(type="image", file=pages[0], start=0.0, end=4.0),
            audio=Audio(file=None, duration=None),
            analysis=(
                "A courier steps into a sealed archive and finds the "
                "missing king's crest."),
            narration=(
                "He was told the archive was empty. The crest said otherwise."),
            word_budget=14,
            hook_score=9.2,
        ),
        Segment(
            id=2,
            visual=Visual(type="image", file=pages[1], start=0.0, end=5.0),
            audio=Audio(file=None, duration=None),
            analysis=(
                "The courier realizes the king has been hiding in plain "
                "sight and the city is about to burn."),
            narration=(
                "The king had been hiding in the one room nobody searched."),
            word_budget=13,
            hook_score=8.4,
        ),
    ]
    save_project(project, path)
    return path
