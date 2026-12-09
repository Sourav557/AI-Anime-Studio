"""Local professional asset library and finishing pass.

All assets are local; no stock download or cloud call is required.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

from core.editor.model import Timeline, TimelineClip
from core.ffmpeg_utils import probe


ROOT = Path(__file__).resolve().parents[2]
ASSET_ROOT = ROOT / "assets"


@dataclass(frozen=True)
class Asset:
    path: str
    kind: str
    orientation: str = "any"
    mood: str = ""
    tags: str = ""

    def to_dict(self) -> dict:
        return {"path": self.path, "kind": self.kind,
                "orientation": self.orientation, "mood": self.mood,
                "tags": self.tags}


def _probe_orientation(path: str) -> str:
    try:
        info = probe(path)
        width = int(info.get("width", 0) or 0)
        height = int(info.get("height", 0) or 0)
    except Exception:
        return "any"
    if width and height:
        if height > width * 1.1:
            return "vertical"
        if width > height * 1.1:
            return "horizontal"
    return "any"


def scan_broll() -> List[Asset]:
    rows = []
    folder = ASSET_ROOT / "broll"
    if not folder.is_dir():
        return rows
    for path in sorted(folder.glob("*.mp4")):
        orientation = "vertical" if path.name.startswith("vertical-") \
            else _probe_orientation(str(path))
        rows.append(Asset(str(path), "broll", orientation,
                          _mood_from_name(path.stem), path.stem))
    return rows


def scan_music() -> List[Asset]:
    rows = []
    folder = ASSET_ROOT / "music"
    if not folder.is_dir():
        return rows
    for path in sorted(folder.glob("*.mp3")):
        rows.append(Asset(str(path), "music", "any",
                          _mood_from_name(path.stem), path.stem))
    return rows


def scan_sfx() -> List[Asset]:
    rows = []
    folder = ASSET_ROOT / "sfx"
    if not folder.is_dir():
        return rows
    for path in sorted(folder.rglob("*.wav")):
        rows.append(Asset(str(path), "sfx", "any",
                          _mood_from_name(path.stem), path.stem))
    return rows


def _mood_from_name(name: str) -> str:
    text = name.lower()
    if any(word in text for word in ("night", "rain", "mystery", "door")):
        return "dark"
    if any(word in text for word in ("surf", "beach", "sea", "oasis")):
        return "calm"
    if any(word in text for word in ("car", "surfer", "business")):
        return "energy"
    if any(word in text for word in ("hit", "impact", "slam")):
        return "impact"
    if any(word in text for word in ("quiet", "long-walk", "ambient")):
        return "calm"
    if any(word in text for word in ("overdrive", "signal")):
        return "dramatic"
    return "neutral"


def choose_broll(aspect: str, mood: str = "dark",
                 exclude: Optional[Iterable[str]] = None) -> Optional[Asset]:
    excluded = set(exclude or [])
    rows = [item for item in scan_broll() if item.path not in excluded]
    preferred = [item for item in rows if item.orientation == aspect]
    if not preferred:
        preferred = rows
    preferred.sort(key=lambda item: (
        0 if item.mood == mood else 1, item.path))
    return preferred[0] if preferred else None


def _text_tokens(text: str) -> set:
    return {token.strip(".,!?;:\"'()[]").lower()
            for token in str(text).split() if len(token) > 2}


def choose_broll_for_text(text: str, aspect: str = "vertical",
                          exclude: Optional[Iterable[str]] = None
                          ) -> Optional[Asset]:
    """Keyword/asset-tag match. This is not a vision model."""
    tokens = _text_tokens(text)
    keywords = {
        "night": ("night", "mystery", "door", "rain"),
        "rain": ("rain", "car", "night"),
        "city": ("urban", "oasis", "business"),
        "sea": ("sea", "beach", "surf", "ocean"),
        "road": ("car", "walk", "street"),
        "calm": ("quiet", "oasis", "sea"),
        "danger": ("night", "door", "smoking"),
    }
    wanted = set()
    for token, tags in keywords.items():
        if token in tokens:
            wanted.update(tags)
    excluded = set(exclude or [])
    rows = [item for item in scan_broll() if item.path not in excluded]
    preferred = [item for item in rows if item.orientation == aspect] or rows
    if not preferred:
        return None
    preferred.sort(key=lambda item: (
        -len(wanted & _text_tokens(item.tags)), item.path))
    return preferred[0]


def choose_music(mood: str = "calm") -> Optional[Asset]:
    rows = scan_music()
    rows.sort(key=lambda item: (
        0 if item.mood == mood else 1, 0 if "quiet" in item.path else 1,
        item.path))
    return rows[0] if rows else None


def choose_sfx(kind: str = "impact") -> Optional[Asset]:
    rows = scan_sfx()
    rows.sort(key=lambda item: (
        0 if kind in item.path.lower() else 1, item.path))
    return rows[0] if rows else None


def _add_track1(timeline: Timeline, asset: Asset, start: float,
                duration: float, name: str = "B-roll") -> TimelineClip:
    clip = TimelineClip(
        source_path=asset.path, start=start, duration=duration,
        track=1, media_type="video", role="video", name=name,
        opacity=0.92)
    timeline.add(clip)
    return clip


def professional_finish(timeline: Timeline, project=None,
                        broll_every: int = 4,
                        max_reframes: int = 6) -> dict:
    """Add local B-roll, music, SFX, grade and face reframe.

    This is a finishing layer, not a replacement for the story edit.
    """
    report = {"broll": 0, "music": 0, "sfx": 0, "graded": 0,
              "reframed": 0}
    videos = sorted(
        (clip for clip in timeline.clips
         if clip.role == "video" and clip.track == 0),
        key=lambda clip: clip.start)
    if not videos:
        return report
    width = int((getattr(project, "settings", {}) or {}).get("width", 1080))
    height = int((getattr(project, "settings", {}) or {}).get("height", 1920))
    aspect = "vertical" if height > width else "horizontal"

    # B-roll at wider story transitions, never at time zero and never over
    # an existing B-roll.
    existing_broll = [clip for clip in timeline.clips
                      if clip.name == "B-roll"]
    used = []
    if not existing_broll:
        for index, video in enumerate(videos):
            if index < broll_every or index % broll_every:
                continue
            if video.start < 0.8:
                continue
            asset = choose_broll(aspect, "dark", used)
            if asset is None:
                break
            used.append(asset.path)
            _add_track1(timeline, asset, video.start, 1.6)
            report["broll"] += 1
            if report["broll"] >= 6:
                break

    # One ducked music bed for the whole cut.
    if not any(clip.role == "audio" and clip.audio_bus == "music"
               for clip in timeline.clips):
        music = choose_music("calm")
        if music is not None:
            duration = float(probe(music.path).get("duration", 0.0) or 0.0)
            if duration > 0:
                timeline.add(TimelineClip(
                    source_path=music.path, start=0.0,
                    duration=min(timeline.duration, duration), track=2,
                    media_type="audio", role="audio", name="Music bed",
                    audio_bus="music", volume=0.08, duck=True,
                    duck_level=0.22))
                report["music"] = 1

    # A few restrained SFX hits on hard cuts.
    if not any(clip.role == "audio" and clip.audio_bus == "effects"
               for clip in timeline.clips):
        sfx = choose_sfx("impact")
        if sfx is not None:
            for video in videos[3:6]:
                try:
                    duration = float(probe(sfx.path).get("duration", 0.8) or 0.8)
                except Exception:
                    duration = 0.8
                timeline.add(TimelineClip(
                    source_path=sfx.path, start=video.start,
                    duration=min(1.2, max(0.2, duration)), track=2,
                    media_type="audio", role="audio", name="SFX",
                    audio_bus="effects", volume=0.32))
                report["sfx"] += 1

    # Gentle grade + face-aware reframe on image panels.
    for clip in videos:
        if clip.media_type == "image":
            clip.effects.update({
                "brightness": float(clip.effects.get("brightness", 0.0)) + 0.02,
                "contrast": float(clip.effects.get("contrast", 0.0)) + 0.05,
                "saturation": float(clip.effects.get("saturation", 0.0)) + 0.04,
            })
            report["graded"] += 1
            if report["reframed"] >= max_reframes:
                continue
            try:
                from core.agent.media_analysis import detect_faces
                faces = detect_faces(clip.source_path)
            except Exception:
                faces = []
            if faces:
                from core.agent.active_speaker import apply_active_speaker
                if apply_active_speaker(clip, clip.duration):
                    report["reframed"] += 1
    timeline._sort()
    return report
