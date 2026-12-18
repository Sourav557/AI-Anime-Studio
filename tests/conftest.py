"""Isolate app data (preferences, recents) from the developer's real profile.

Preferences now persist theme/recent-view across launches, so tests must
not read or write the user's actual data directory.

Also synthesize the gitignored media fixtures some tests assume
(``samples/test.mp4`` and ``acceptance/pilot_3min.json``) when they are
absent, so a clean checkout runs the same suite as the dev machine.
Existing real fixtures are never overwritten.
"""
import json
import os
import shutil
import subprocess
import tempfile

os.environ.setdefault(
    "ANIME_DATA_DIR", tempfile.mkdtemp(prefix="aas-tests-"))
os.environ.setdefault("ANIME_NO_RELINK_PROMPT", "1")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ensure_sample_video():
    path = os.path.join(_ROOT, "samples", "test.mp4")
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        return path
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # 12s of moving test pattern + tone: enough for trim/split/ingest
    # tests that reference samples/test.mp4 as a 6s clip.
    subprocess.run(
        [ffmpeg, "-y", "-f", "lavfi",
         "-i", "testsrc2=size=320x240:rate=24:duration=12",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", path],
        capture_output=True, timeout=120, check=False)
    return path


def _ensure_pilot_project(sample_video):
    path = os.path.join(_ROOT, "acceptance", "pilot_3min.json")
    if os.path.exists(path):
        return
    if not os.path.exists(sample_video):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    beats = [
        ("setup", "A courier arrives in the sealed city at dawn."),
        ("setup", "The archive guard warns him the king is missing."),
        ("rising", "He finds a crest hidden beneath the floorboards."),
        ("rising", "A rival hunter tracks him through the market."),
        ("rising", "The courier escapes across the rooftops at dusk."),
        ("midpoint", "He learns the king never left the archive."),
        ("rising", "The city watch seals every gate before nightfall."),
        ("rising", "A fire breaks out in the lower stacks."),
        ("climax", "The courier confronts the hunter in the burning hall."),
        ("climax", "The hidden king finally steps into the light."),
        ("falling", "The watch stands down and the gates reopen."),
        ("resolution", "At sunrise the courier leaves the city free."),
    ]
    segments = []
    for index, (beat, narration) in enumerate(beats):
        start = float((index % 6) * 1.5)
        segments.append({
            "id": index + 1,
            "visual": {"type": "clip", "file": sample_video,
                       "start": start, "end": start + 15.0},
            "dialogue": [{"start": start, "end": start + 2.0,
                          "text": narration}],
            "analysis": narration,
            "narration": narration,
            "word_budget": 18,
            "audio": {"file": None, "duration": None},
            "characters": ["Courier"],
            "hook_score": 8.0,
            "analysis_data": {"beat": beat},
        })
    project = {
        "schema_version": 1,
        "name": "Pilot 3min (synthetic fixture)",
        "source_type": "anime",
        "source_files": [sample_video],
        "settings": {"language": "en", "llm": "mock",
                     "width": 320, "height": 240, "fps": 24,
                     "caption_mode": "burn_in"},
        "cast": [{"name": "Courier"}],
        "story_so_far": "A courier searches a sealed city for its king.",
        "segments": segments,
        "thumbnails": [],
        "selected_thumbnail": None,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project, handle, indent=2)


def _ensure_chapter_project():
    path = os.path.join(_ROOT, "acceptance", "full_chapter_clean.json")
    if os.path.exists(path):
        return
    pages = [os.path.join(_ROOT, "samples", "comic_pages", name)
             for name in ("page_1.jpg", "page_1_draw_2.jpg")]
    if not all(os.path.exists(page) for page in pages):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    segments = [{
        "id": index + 1,
        "visual": {"type": "image", "file": page,
                   "start": 0.0, "end": 4.0},
        "dialogue": [], "analysis": "Synthetic chapter panel.",
        "narration": "The courier enters the archive.",
        "word_budget": 12,
        "audio": {"file": None, "duration": None},
        "characters": ["Courier"], "hook_score": 8.0,
        "analysis_data": {},
    } for index, page in enumerate(pages)]
    project = {
        "schema_version": 1, "name": "Full Chapter (synthetic fixture)",
        "source_type": "comic", "source_files": pages,
        "settings": {"language": "en", "llm": "mock", "width": 1080,
                     "height": 1920, "fps": 30,
                     "caption_mode": "burn_in"},
        "cast": [{"name": "Courier"}], "story_so_far": "",
        "segments": segments, "thumbnails": [],
        "selected_thumbnail": None,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(project, handle, indent=2)


try:
    _ensure_pilot_project(_ensure_sample_video())
    _ensure_chapter_project()
except Exception:
    # Fixture synthesis is best-effort; tests that need the files will
    # report the real absence instead of conftest masking it.
    pass
